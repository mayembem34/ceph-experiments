#!/usr/bin/env python3
"""Serial fixed-live and grouped lifecycle workloads for Ceph."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import itertools
import json
import math
import os
import random
import re
import resource
import signal
import sys
import threading
import time
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from ceph_crud_benchmark import (
    CephFSBackend, RadosBackend, S3Backend, cpu_times, host_snapshot,
    parse_size, validate_cephfs_mount,
)

RUN_PATTERN = re.compile(r"ceph-scale-[0-9a-f]{24}")


def utc():
    return datetime.now(timezone.utc).isoformat()


def shuffled_ids(count, seed):
    """Repeatable permutation with constant memory."""
    rng = random.Random(seed)
    step = rng.randrange(1, count + 1)
    while math.gcd(step, count) != 1:
        step = rng.randrange(1, count + 1)
    offset = rng.randrange(count)
    return ((step * i + offset) % count for i in range(count))


def payload(seed, item, version, size):
    return hashlib.shake_128(f"{seed}:{item}:{version}".encode()).digest(size)


class Groups:
    def __init__(self, args, run_id):
        self.args = args
        self.run_id = run_id
        self.interface = args.interface
        if self.interface == "cephfs":
            self.mount = Path(args.cephfs_root).resolve()
            validate_cephfs_mount(self.mount)
            self.root = self.mount / run_id
            # One root per trial. Create groups at their measured phase.
            self.backend = None
        elif self.interface == "rados":
            self.backend = RadosBackend(args.ceph_conf, args.rados_id, args.rados_pool)
        else:
            self.backend = S3Backend(args.s3_endpoint, "", args.s3_region, check_bucket=False)

    def name(self, group):
        return f"{self.run_id}-{group:04d}"

    def open(self, cleanup=False):
        if self.interface == "cephfs":
            self.backend = TrialFilesystem(self.root, not self.args.no_fsync, cleanup)

    def select(self, group):
        name = self.name(group)
        if self.interface == "cephfs":
            path = self.root / name
            if path.is_symlink():
                raise RuntimeError(f"Unexpected symlink: {path}")
            self.backend.root = path
        elif self.interface == "rados":
            self.backend.ioctx.set_namespace(name)
        else:
            self.backend.bucket = name
        return self.backend

    def create(self, group):
        backend = self.select(group)
        if self.interface == "cephfs":
            backend.root.mkdir(mode=0o700)
            for prefix in range(self.args.prefixes):
                (backend.root / f"part-{prefix:04d}").mkdir(mode=0o700)
        elif self.interface == "s3":
            backend.client.create_bucket(Bucket=backend.bucket)

    def names(self, group, listing=None):
        backend = self.select(group)
        if self.interface == "cephfs":
            if self.args.prefixes:
                for prefix in range(self.args.prefixes):
                    folder = backend.root / f"part-{prefix:04d}"
                    if folder.is_symlink():
                        raise RuntimeError(f"Unexpected symlink: {folder}")
                    if folder.exists():
                        with os.scandir(folder) as entries:
                            for entry in entries:
                                yield f"{folder.name}/{entry.name}"
            else:
                with os.scandir(backend.root) as entries:
                    for entry in entries:
                        yield entry.name
        elif self.interface == "rados":
            for obj in backend.ioctx.list_objects():
                yield obj.key
        else:
            paginator = backend.client.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=backend.bucket):
                if listing is not None:
                    listing["s3_pages"] += 1
                for obj in page.get("Contents", ()):
                    yield obj["Key"]

    def remove(self, group, missing_ok=False):
        backend = self.select(group)
        if self.interface == "cephfs":
            if missing_ok and not backend.root.exists():
                return
            for prefix in range(self.args.prefixes):
                folder = backend.root / f"part-{prefix:04d}"
                if not missing_ok or folder.exists():
                    folder.rmdir()
            backend.root.rmdir()
        elif self.interface == "s3":
            backend.client.delete_bucket(Bucket=backend.bucket)

    def finish(self):
        if self.interface == "cephfs" and self.root.exists():
            self.root.rmdir()

    def close(self):
        if self.interface != "cephfs":
            self.backend.close()
            if self.interface == "s3":
                self.backend.client.close()


class TrialFilesystem(CephFSBackend):
    def __init__(self, root, fsync, cleanup):
        self.root = root
        self.fsync = fsync
        if root.is_symlink():
            raise RuntimeError(f"Unexpected symlink: {root}")
        if not cleanup:
            root.mkdir(mode=0o700)


class Latencies:
    """Fixed-resolution logarithmic histogram. Bucket bounds are about 2% apart."""
    step = math.log1p(0.02)

    def __init__(self):
        self.bins = Counter()
        self.count = self.total_ns = self.bytes = self.failures = self.requests = 0

    def observe(self, ns, size, requests):
        self.bins[int(math.log(max(1, ns)) / self.step)] += 1
        self.count += 1
        self.total_ns += ns
        self.bytes += size
        self.requests += requests

    def summary(self):
        result = {
            "successes": self.count, "failures": self.failures,
            "attempts": self.count + self.failures, "data_calls": self.requests,
            "logical_payload_bytes": self.bytes,
            "mean_ms": self.total_ns / self.count / 1e6 if self.count else None,
        }
        for pct in (50, 95, 99):
            rank = math.ceil(self.count * pct / 100)
            total = 0
            result[f"p{pct}_ms"] = None
            for bucket, count in sorted(self.bins.items()):
                total += count
                if total >= rank:
                    result[f"p{pct}_ms"] = math.exp((bucket + 0.5) * self.step) / 1e6
                    break
        return result


class Recorder:
    def __init__(self, output, args):
        self.output = output
        self.args = args
        self.phase = "startup"
        self.stop = threading.Event()
        self.thread = None

    def __enter__(self):
        self.windows = (self.output / "windows.jsonl").open("w", buffering=1)
        self.phases = (self.output / "phases.jsonl").open("w", buffering=1)
        self.listings = (self.output / "listings.jsonl").open("w", buffering=1)
        self.samples = (self.output / "resources.jsonl").open("w", buffering=1)
        self.thread = threading.Thread(target=self.sample, daemon=True)
        self.thread.start()
        return self

    def sample(self):
        while True:
            sample = host_snapshot()
            sample.update(phase=self.phase, cpu_ticks=cpu_times(),
                          process_cpu_seconds=time.process_time(),
                          peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024)
            try:
                status = Path("/proc/self/status").read_text()
                sample["rss_bytes"] = int(re.search(r"^VmRSS:\s+(\d+)", status, re.M)[1]) * 1024
                net = Path("/proc/net/dev").read_text().splitlines()[2:]
                sample["network_bytes"] = {
                    line.split(":")[0].strip(): [int(line.split(":")[1].split()[i]) for i in (0, 8)]
                    for line in net
                }
            except (OSError, TypeError, ValueError, IndexError):
                pass
            self.samples.write(json.dumps(sample) + "\n")
            if self.stop.wait(self.args.sample_interval):
                break

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join()
        for stream in (self.windows, self.phases, self.listings, self.samples):
            stream.close()

    def measure(self, name, task):
        self.phase = name
        self.stats = defaultdict(Latencies)
        self.window = defaultdict(Latencies)
        self.started_at = self.window_at = utc()
        self.start = self.window_start = time.monotonic()
        cpu_start = self.window_cpu = time.process_time()
        self.live = getattr(self, "live", 0)
        try:
            task()
        finally:
            elapsed = time.monotonic() - self.start
            cpu = time.process_time() - cpu_start
            self.flush_window()
            successes = sum(x.count for x in self.stats.values())
            phase = {
                "phase": name, "started_at": self.started_at, "ended_at": utc(),
                "elapsed_seconds": elapsed, "process_cpu_seconds": cpu,
                "cpu_seconds_per_1000_ops": cpu * 1000 / successes if successes else None,
                "ops_per_second": successes / elapsed if elapsed else None,
                "peak_rss_bytes_since_start": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
                "operations": {op: stat.summary() for op, stat in self.stats.items()},
            }
            self.phases.write(json.dumps(phase) + "\n")
            print(f"{name}: {successes} successful operations in {elapsed:.3f}s", flush=True)

    def flush_window(self):
        if not self.window:
            return
        self.windows.write(json.dumps({
            "phase": self.phase, "started_at": self.window_at, "ended_at": utc(),
            "elapsed_seconds": time.monotonic() - self.window_start,
            "process_cpu_seconds": time.process_time() - self.window_cpu,
            "live_items_at_end": self.live,
            "operations": {op: stat.summary() for op, stat in self.window.items()},
        }) + "\n")
        self.window.clear()
        self.window_at, self.window_start, self.window_cpu = utc(), time.monotonic(), time.process_time()

    def call(self, operation, action, *args, size=0, requests=1, expected=None, live_delta=0):
        before = time.perf_counter_ns()
        try:
            result = action(*args)
            duration = time.perf_counter_ns() - before
            if expected is not None and result != expected:
                raise RuntimeError(f"{operation}: payload or count verification failed")
        except Exception:
            self.stats[operation].failures += 1
            self.window[operation].failures += 1
            raise
        for stat in (self.stats[operation], self.window[operation]):
            stat.observe(duration, size, requests)
        self.live += live_delta
        if time.monotonic() - self.window_start >= self.args.window_seconds:
            self.flush_window()
        return result


class Trial:
    def __init__(self, args, groups, recorder):
        self.args = args
        self.groups = groups
        self.rec = recorder

    def key(self, item):
        name = f"item-{item:012d}"
        if self.args.prefixes:
            prefix = (item // self.args.groups) % self.args.prefixes
            name = f"part-{prefix:04d}/{name}"
        return name

    def value(self, item, version):
        return payload(self.args.seed, item, version, self.args.payload_size)

    def item(self, operation, item, version=0):
        key = self.key(item)
        backend = self.groups.select(item % self.args.groups)
        size = self.args.payload_size
        if operation in ("create", "overwrite"):
            # Backend 'update' and 'create' share the data path for object stores.
            action = backend.create if operation == "create" else backend.update
            self.rec.call(operation, action, key, self.value(item, version),
                          size=size, live_delta=int(operation == "create"))
        elif operation in ("read", "verify_update"):
            expected = self.value(item, version)
            if operation == "verify_update" and self.args.update == "partial":
                offset, patch = self.patch(item)
                expected = expected[:offset] + patch + expected[offset + len(patch):]
            self.rec.call(operation, backend.read, key, size + 1,
                          size=size, expected=expected)
        elif operation == "partial_update":
            offset, patch = self.patch(item)
            s3 = self.args.interface == "s3"
            self.rec.call(operation, backend.partial_update, key, patch, offset,
                          size=len(patch), requests=2 if s3 else 1)
        else:
            self.rec.call("delete", backend.delete, key, live_delta=-1)

    def patch(self, item):
        patch_size = self.args.payload_size // 4
        return self.args.payload_size // 2, payload(self.args.seed, item, 1, patch_size)

    def batch(self, operation, items, version=0):
        for item in items:
            self.item(operation, item, version)

    def list_count(self, group):
        started = time.monotonic()
        listing = {"s3_pages": 0} if self.args.interface == "s3" else {}
        names = iter(self.groups.names(group, listing))
        first = next(names, None)
        first_seconds = time.monotonic() - started if first is not None else None
        count = (1 + sum(1 for _ in names)) if first is not None else 0
        elapsed = time.monotonic() - started
        self.rec.listings.write(json.dumps({
            "phase": self.rec.phase, "group": group, "entries": count,
            "first_entry_seconds": first_seconds, "elapsed_seconds": elapsed,
            "entries_per_second": count / elapsed if elapsed else None, **listing,
        }) + "\n")
        return count

    def verify_empty(self):
        for group in range(self.args.groups):
            self.rec.call("enumerate_empty", self.list_count, group, expected=0, requests=0)

    def group_phase(self, operation, action):
        for group in range(self.args.groups):
            self.rec.call(operation, action, group, requests=0)

    def run(self):
        args = self.args
        rec = self.rec
        if args.interface != "rados":
            rec.measure("create_groups", lambda: self.group_phase("create_group", self.groups.create))
        if args.interface == "s3":
            rec.measure("verify_groups", lambda: self.group_phase(
                "check_bucket_versioning", lambda group: self.groups.select(group).check_unversioned()
            ))
        if args.workload == "lifecycle":
            rec.measure("populate", lambda: self.batch("create", range(args.count)))
            rec.measure("read", lambda: self.batch("read", shuffled_ids(args.count, args.seed)))

            def enumerate_groups():
                for group in range(args.groups):
                    count = len(range(group, args.count, args.groups))
                    rec.call("enumerate_group", self.list_count, group, expected=count, requests=0)

            rec.measure("enumerate", enumerate_groups)
            operation = "partial_update" if args.update == "partial" else "overwrite"
            rec.measure("update", lambda: self.batch(operation, range(args.count), 1))
            verify = itertools.islice(shuffled_ids(args.count, args.seed + 1), args.verify_samples)
            version = int(args.update == "full")
            rec.measure("verify_updates", lambda: self.batch("verify_update", verify, version))
            rec.measure("delete", lambda: self.batch("delete", range(args.count)))
        else:
            rec.measure("preload", lambda: self.batch("create", range(args.live_items)))

            def fixed_live():
                for old in range(args.count // 4):
                    new = old + args.live_items
                    self.item("create", new)
                    self.item("read", old, int(old >= args.live_items))
                    self.item("overwrite", new, 1)
                    self.item("delete", old)

            rec.measure("fixed_live", fixed_live)
            first_live = args.count // 4
            rec.measure("drain", lambda: self.batch("delete", range(first_live, first_live + args.live_items)))
        rec.measure("verify_empty", self.verify_empty)
        if args.interface != "rados":
            rec.measure("remove_groups", lambda: self.group_phase("remove_group", self.groups.remove))
        self.groups.finish()
        rec.measure("post_run_baseline", lambda: time.sleep(args.baseline_seconds))


def cleanup(args, groups, run_id):
    """Delete only benchmark keys in groups derived from this manifest."""
    groups.open(cleanup=True)
    pattern = re.compile(r"(?:part-(\d{4})/)?item-(\d{12})")
    limit = args.count if args.workload == "lifecycle" else args.live_items + args.count // 4
    for group in range(args.groups):
        try:
            if args.interface == "s3":
                groups.select(group).check_unversioned()
            while True:
                names = groups.names(group)
                try:
                    batch = list(itertools.islice(names, 1000))
                finally:
                    names.close()
                if not batch:
                    break
                for key in batch:
                    match = pattern.fullmatch(key)
                    if not match:
                        raise RuntimeError(f"Unexpected key in {groups.name(group)}: {key!r}")
                    prefix, item = match.groups()
                    item = int(item)
                    expected_prefix = f"{(item // args.groups) % args.prefixes:04d}" if args.prefixes else None
                    if item >= limit or item % args.groups != group or prefix != expected_prefix:
                        raise RuntimeError(f"Unexpected item placement in {groups.name(group)}: {key!r}")
                backend = groups.select(group)
                for key in batch:
                    backend.delete(key)
            groups.remove(group, missing_ok=True)
        except FileNotFoundError:
            if args.interface != "cephfs" or groups.select(group).root.exists():
                raise
        except Exception as exc:
            code = getattr(exc, "response", {}).get("Error", {}).get("Code")
            if args.interface != "s3" or code not in {"NoSuchBucket", "404"}:
                raise
    groups.finish()
    print(f"Removed remaining benchmark data for {run_id}")


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--interface", choices=("cephfs", "rados", "s3"))
    p.add_argument("--workload", choices=("lifecycle", "fixed-live"), default="lifecycle")
    p.add_argument("--count", type=int, default=1000)
    p.add_argument("--groups", type=int, default=32)
    p.add_argument("--prefixes", type=int, default=0, help="Second-level directories or object prefixes per group")
    p.add_argument("--live-items", type=int, default=1000)
    p.add_argument("--payload-size", type=parse_size, default=4096)
    p.add_argument("--update", choices=("full", "partial"), default="full")
    p.add_argument("--trial", type=int, default=1)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--sample-interval", type=float, default=1)
    p.add_argument("--window-seconds", type=float, default=10)
    p.add_argument("--baseline-seconds", type=float, default=10)
    p.add_argument("--verify-samples", type=int, default=100)
    p.add_argument("--output-dir", type=Path, default=Path("ceph-benchmark-results"))
    p.add_argument("--cleanup", type=Path, help="Clean up the run described by this manifest.json")
    p.add_argument("--cephfs-root")
    p.add_argument("--no-fsync", action="store_true")
    p.add_argument("--ceph-conf", default="/etc/ceph/ceph.conf")
    p.add_argument("--rados-id", default="client.bench")
    p.add_argument("--rados-pool")
    p.add_argument("--s3-endpoint")
    p.add_argument("--s3-region", default="us-east-1")
    return p


def check_args(p, args):
    if not 1 <= args.count <= 1000000:
        p.error("--count must be between 1 and 1000000")
    if args.workload == "fixed-live" and (args.count % 4 or args.update != "full"):
        p.error("fixed-live requires a count divisible by four and full overwrites")
    capacity = args.count if args.workload == "lifecycle" else args.live_items
    if not 1 <= args.groups <= min(1000, capacity) or not 1 <= args.live_items <= 1000000:
        p.error("Use 1–1000 groups, at most one group per item, and 1–1000000 live items")
    if not 0 <= args.prefixes <= 64 or not 4 <= args.payload_size <= 16 * 1024**2:
        p.error("Use 0–64 prefixes per group and payloads between 4 bytes and 16 MiB")
    if not all(math.isfinite(x) and x > 0 for x in (args.sample_interval, args.window_seconds)):
        p.error("Sampling and window intervals must be finite and positive")
    if not math.isfinite(args.baseline_seconds) or args.baseline_seconds < 0 or args.verify_samples < 0 or args.trial < 1:
        p.error("Use nonnegative baseline and verification counts and a positive trial number")
    if args.interface == "cephfs" and not args.cephfs_root:
        p.error("CephFS requires --cephfs-root")
    if args.interface == "rados" and (not args.rados_pool or not args.rados_id.startswith("client.")):
        p.error("RADOS requires a dedicated --rados-pool and a client.* identity")
    if args.interface == "s3":
        endpoint = urlsplit(args.s3_endpoint or "")
        if endpoint.scheme not in {"http", "https"} or not endpoint.hostname or endpoint.username or endpoint.password or endpoint.query:
            p.error("S3 requires an HTTP(S) endpoint URL without embedded credentials")
    if args.interface not in {"cephfs", "rados", "s3"}:
        p.error("--interface is required")


def write_manifest(path, document):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(document, indent=2) + "\n")
    temporary.replace(path)


def interrupt(signum, _frame):
    raise KeyboardInterrupt(f"signal {signum}")


def main():
    p = parser()
    args = p.parse_args()
    cleanup_path = args.cleanup
    if cleanup_path:
        document = json.loads(cleanup_path.read_text())
        run_id = document["run_id"]
        if not RUN_PATTERN.fullmatch(run_id) or cleanup_path.parent.name != run_id or document["schema"] != 1:
            p.error("Expected a manifest generated by this scaling runner")
        args = argparse.Namespace(**document["configuration"])
        output = cleanup_path.parent
    else:
        run_id = "ceph-scale-" + uuid.uuid4().hex[:24]
        output = args.output_dir / run_id
        if args.cephfs_root:
            args.cephfs_root = str(Path(args.cephfs_root).resolve())
        if args.interface == "rados":
            args.ceph_conf = str(Path(args.ceph_conf).resolve())
    check_args(p, args)
    if not cleanup_path:
        if args.interface == "cephfs":
            mount = Path(args.cephfs_root)
            if Path(args.output_dir).resolve().is_relative_to(mount):
                p.error("Write reports outside the CephFS benchmark mount")
        output.mkdir(parents=True, mode=0o700)
        settings = {key: value for key, value in vars(args).items() if key not in {"output_dir", "cleanup"}}
        document = {"schema": 1, "run_id": run_id, "started_at": utc(),
                    "status": "running", "configuration": settings,
                    "group_lifecycle": "not_applicable" if args.interface == "rados" else "measured"}
    manifest = output / "manifest.json"
    print(f"Run {run_id} | manifest {manifest}", flush=True)
    with (output / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not cleanup_path:
            write_manifest(manifest, document)
        groups = None
        try:
            groups = Groups(args, run_id)
            if cleanup_path:
                cleanup(args, groups, run_id)
                document["cleanup_completed_at"] = utc()
            else:
                groups.open()
                with Recorder(output, args) as rec:
                    rec.measure("idle_baseline", lambda: time.sleep(args.baseline_seconds))
                    Trial(args, groups, rec).run()
                document["status"] = "completed"
        except (Exception, KeyboardInterrupt) as exc:
            if not cleanup_path:
                document["status"] = "interrupted" if isinstance(exc, KeyboardInterrupt) else "failed"
            document["error"] = f"{type(exc).__name__}: {exc}"
            print(document["error"], file=sys.stderr)
            return 130 if isinstance(exc, KeyboardInterrupt) else 1
        finally:
            if not cleanup_path:
                document["ended_at"] = utc()
            write_manifest(manifest, document)
            if groups is not None:
                groups.close()
    return 0


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupt)
    sys.exit(main())
