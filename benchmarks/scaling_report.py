#!/usr/bin/env python3
"""Export phase measurements or collect Prometheus time series for a trial."""
import argparse
import csv
import json
import math
import sys
from pathlib import Path
from statistics import median
from urllib.parse import urlencode
from urllib.request import urlopen


def phase_rows(root):
    for manifest in sorted(root.glob("ceph-scale-*/manifest.json")):
        run = json.loads(manifest.read_text())
        if run["status"] != "completed":
            continue
        config = run["configuration"]
        with manifest.with_name("phases.jsonl").open() as phases:
            for line in phases:
                phase = json.loads(line)
                for op, metrics in phase["operations"].items():
                    yield {
                        **{key: config[key] for key in ("interface", "workload", "count", "groups",
                           "prefixes", "live_items", "payload_size", "update", "no_fsync", "trial", "seed")},
                        "run_id": run["run_id"], "phase": phase["phase"], "operation": op,
                        "phase_elapsed_seconds": phase["elapsed_seconds"],
                        "phase_cpu_seconds": phase["process_cpu_seconds"],
                        "phase_cpu_seconds_per_1000_ops": phase["cpu_seconds_per_1000_ops"],
                        "phase_ops_per_second": phase["ops_per_second"],
                        "peak_rss_bytes_since_start": phase["peak_rss_bytes_since_start"],
                        **metrics,
                    }


def summarize(root):
    rows = list(phase_rows(root))
    if not rows:
        raise SystemExit("No completed trial with operation measurements found")
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)


def scaling(root):
    series = {}
    seen = set()
    for row in phase_rows(root):
        if row["phase"] in {"idle_baseline", "post_run_baseline", "verify_groups", "preload",
                            "verify_updates", "verify_empty", "drain", "create_groups", "remove_groups"}:
            continue
        key = tuple(row[item] for item in ("interface", "workload", "groups", "prefixes",
                    "live_items", "payload_size", "update", "no_fsync", "phase"))
        unique = (row["run_id"], row["phase"])
        if unique not in seen:
            seen.add(unique)
            series.setdefault(key, {}).setdefault(row["count"], []).append(row["phase_elapsed_seconds"])
    writer = csv.writer(sys.stdout)
    writer.writerow(["interface", "workload", "groups", "prefixes", "live_items", "payload_size",
                     "update", "no_fsync", "phase", "count", "trials", "median_seconds", "adjacent_log_slope"])
    for key, counts in sorted(series.items()):
        previous = None
        for count, times in sorted(counts.items()):
            elapsed = median(times)
            slope = None
            if previous and elapsed > 0 and previous[1] > 0:
                slope = math.log(elapsed / previous[1]) / math.log(count / previous[0])
            writer.writerow([*key, count, len(times), elapsed, slope])
            previous = count, elapsed


def prometheus(manifest, base_url, query_file, step):
    run = json.loads(manifest.read_text())
    queries = json.loads(query_file.read_text())
    if not run.get("ended_at") or not queries:
        raise SystemExit("Provide a finished trial and a nonempty JSON object of named PromQL expressions")
    results = {}
    failed = False
    for name, query in queries.items():
        params = urlencode({"query": query, "start": run["started_at"], "end": run["ended_at"], "step": step})
        with urlopen(f"{base_url.rstrip('/')}/api/v1/query_range?{params}", timeout=60) as response:
            result = json.load(response)["data"]["result"]
        results[name] = result
        if not result:
            print(f"No samples returned for {name}", file=sys.stderr)
            failed = True
    print(json.dumps({"run_id": run["run_id"], "queries": queries, "step": step, "series": results}, indent=2))
    if failed:
        raise SystemExit(2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("phases", "scaling"):
        command = commands.add_parser(name)
        command.add_argument("results_dir", type=Path)
    command = commands.add_parser("prometheus")
    command.add_argument("manifest", type=Path)
    command.add_argument("--url", required=True)
    command.add_argument("--queries", type=Path, required=True)
    command.add_argument("--step", default="15s")
    args = parser.parse_args()
    if args.command == "prometheus":
        prometheus(args.manifest, args.url, args.queries, args.step)
    elif args.command == "scaling":
        scaling(args.results_dir)
    else:
        summarize(args.results_dir)


if __name__ == "__main__":
    main()
