#!/usr/bin/env python3
"""Bounded CRUD benchmark for CephFS, native RADOS, and S3/RGW.

Each object/file follows create -> read -> overwrite -> read-after-update ->
delete -> verify-absent. Timed operation latency excludes the subsequent
content/absence verification. This intentionally runs serially (one request at
a time) to provide a low-load baseline; it does not benchmark RBD.

Dependencies:
  * CephFS: a mounted CephFS path (kernel client)
  * RADOS: Ceph's Python rados binding and a Ceph config/keyring
  * S3/RGW: boto3 and AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY environment vars
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import platform
import statistics
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


def parse_size(value: str) -> int:
    text = value.strip().upper()
    units = {"K": 1024, "KB": 1024, "M": 1024**2, "MB": 1024**2,
             "G": 1024**3, "GB": 1024**3}
    multiplier = 1
    for suffix, factor in units.items():
        if text.endswith(suffix):
            text = text[:-len(suffix)].strip()
            multiplier = factor
            break
    try:
        result = int(text) * multiplier
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Invalid size {value!r}; use e.g. 4K, 1M") from exc
    if result <= 0:
        raise argparse.ArgumentTypeError("Sizes must be greater than zero")
    return result


def parse_sizes(value: str) -> list[int]:
    try:
        sizes = [parse_size(part) for part in value.split(",") if part.strip()]
    except argparse.ArgumentTypeError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc
    if not sizes:
        raise argparse.ArgumentTypeError("Provide at least one size")
    return sizes


def payload_for(key: str, version: int, size: int) -> bytes:
    seed = hashlib.sha256(f"{key}:{version}".encode()).digest()
    return (seed * math.ceil(size / len(seed)))[:size]


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * pct / 100
    lo = math.floor(position)
    hi = math.ceil(position)
    if lo == hi:
        return ordered[lo]
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (position - lo)


class Backend:
    def create(self, key: str, data: bytes) -> None:
        raise NotImplementedError

    def read(self, key: str, size: int) -> bytes:
        raise NotImplementedError

    def update(self, key: str, data: bytes) -> None:
        raise NotImplementedError

    def partial_update(self, key: str, data: bytes, offset: int) -> None:
        raise NotImplementedError

    def delete(self, key: str) -> None:
        raise NotImplementedError

    def is_absent(self, key: str) -> bool:
        raise NotImplementedError

    def cleanup(self, key: str) -> None:
        try:
            self.delete(key)
        except Exception:
            pass

    def close(self) -> None:
        pass


class CephFSBackend(Backend):
    def __init__(self, root: Path, run_id: str, fsync: bool):
        self.root = root / f"ceph-crud-{run_id}"
        self.root.mkdir(mode=0o700, parents=True, exist_ok=False)
        self.fsync = fsync

    def _path(self, key: str) -> Path:
        return self.root / key

    def create(self, key: str, data: bytes) -> None:
        with self._path(key).open("xb") as stream:
            stream.write(data)
            stream.flush()
            if self.fsync:
                os.fsync(stream.fileno())

    def read(self, key: str, size: int) -> bytes:
        with self._path(key).open("rb") as stream:
            return stream.read()

    def update(self, key: str, data: bytes) -> None:
        with self._path(key).open("r+b") as stream:
            stream.seek(0)
            stream.write(data)
            stream.truncate()
            stream.flush()
            if self.fsync:
                os.fsync(stream.fileno())

    def partial_update(self, key: str, data: bytes, offset: int) -> None:
        with self._path(key).open("r+b") as stream:
            stream.seek(offset)
            stream.write(data)
            stream.flush()
            if self.fsync:
                os.fsync(stream.fileno())

    def delete(self, key: str) -> None:
        self._path(key).unlink()
        if self.fsync:
            fd = os.open(self._path(key).parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(fd)
            finally:
                os.close(fd)

    def is_absent(self, key: str) -> bool:
        return not self._path(key).exists()

    def cleanup(self, key: str) -> None:
        try:
            self._path(key).unlink(missing_ok=True)
        except Exception:
            pass

    def close(self) -> None:
        # Remove only this run's directory, and only if it is empty.
        try:
            self.root.rmdir()
        except OSError:
            pass


class RadosBackend(Backend):
    def __init__(self, conf: str, client_id: str, pool: str):
        try:
            import rados  # type: ignore
        except ImportError as exc:
            raise RuntimeError("Python module 'rados' is required for native RADOS; run with Ceph Python bindings installed") from exc
        self.rados_module = rados
        self.cluster = rados.Rados(conffile=conf, name=client_id)
        self.cluster.connect()
        self.ioctx = self.cluster.open_ioctx(pool)

    def create(self, key: str, data: bytes) -> None:
        self.ioctx.write_full(key, data)

    def read(self, key: str, size: int) -> bytes:
        return self.ioctx.read(key, size)

    def update(self, key: str, data: bytes) -> None:
        self.ioctx.write_full(key, data)

    def partial_update(self, key: str, data: bytes, offset: int) -> None:
        self.ioctx.write(key, data, offset=offset)

    def delete(self, key: str) -> None:
        self.ioctx.remove_object(key)

    def is_absent(self, key: str) -> bool:
        try:
            self.ioctx.stat(key)
            return False
        except self.rados_module.ObjectNotFound:
            return True

    def cleanup(self, key: str) -> None:
        try:
            self.ioctx.remove_object(key)
        except self.rados_module.ObjectNotFound:
            pass
        except Exception:
            pass

    def close(self) -> None:
        try:
            self.ioctx.close()
        finally:
            self.cluster.shutdown()


class S3Backend(Backend):
    def __init__(self, endpoint: str, bucket: str, region: str, *, check_bucket: bool = True):
        try:
            import boto3  # type: ignore
            from botocore.config import Config  # type: ignore
        except ImportError as exc:
            raise RuntimeError("Install boto3 to benchmark S3/RGW: python3 -m pip install boto3") from exc
        self.bucket = bucket
        self.client = boto3.client(
            "s3", endpoint_url=endpoint, region_name=region,
            config=Config(signature_version="s3v4", retries={"total_max_attempts": 1}),
        )
        if check_bucket:
            self.check_unversioned()

    def check_unversioned(self) -> None:
        versioning = self.client.get_bucket_versioning(Bucket=self.bucket)
        if versioning.get("Status"):
            raise RuntimeError("Use a bucket that has never been versioned so DELETE has comparable semantics")

    def create(self, key: str, data: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data)

    def read(self, key: str, size: int) -> bytes:
        response = self.client.get_object(Bucket=self.bucket, Key=key)
        try:
            return response["Body"].read()
        finally:
            response["Body"].close()

    def update(self, key: str, data: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data)

    def partial_update(self, key: str, data: bytes, offset: int) -> None:
        # S3 has no arbitrary in-place byte-range write. Emulate the logical
        # range update by downloading, patching, and replacing the whole object.
        current = self.read(key, 0)
        if offset < 0 or offset + len(data) > len(current):
            raise ValueError("partial update range is outside the object")
        updated = current[:offset] + data + current[offset + len(data):]
        self.client.put_object(Bucket=self.bucket, Key=key, Body=updated)

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def is_absent(self, key: str) -> bool:
        from botocore.exceptions import ClientError  # type: ignore
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return False
        except ClientError as exc:
            status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            code = exc.response.get("Error", {}).get("Code")
            if status == 404 or code in {"404", "NoSuchKey", "NotFound"}:
                return True
            raise


def cpu_times() -> tuple[int, int] | None:
    try:
        with open("/proc/stat", encoding="ascii") as stream:
            fields = stream.readline().split()[1:]
        values = [int(value) for value in fields]
        idle = values[3] + (values[4] if len(values) > 4 else 0)
        return sum(values), idle
    except (OSError, ValueError, IndexError):
        return None


def host_snapshot() -> dict[str, Any]:
    result: dict[str, Any] = {"host": platform.node(), "captured_at": datetime.now(timezone.utc).isoformat()}
    try:
        result["load_average_1_5_15"] = list(os.getloadavg())
    except (AttributeError, OSError):
        result["load_average_1_5_15"] = None
    try:
        values = {}
        with open("/proc/meminfo", encoding="ascii") as stream:
            for line in stream:
                name, _, raw = line.partition(":")
                if name in {"MemTotal", "MemAvailable", "SwapTotal", "SwapFree"}:
                    values[name] = int(raw.strip().split()[0]) * 1024
        result["memory_bytes"] = values
    except (OSError, ValueError, IndexError):
        result["memory_bytes"] = None
    return result


class ResourceSampler:
    """Samples client-host CPU utilization/load while a case is running."""
    def __init__(self, interval: float):
        self.interval = interval
        self.samples: list[dict[str, Any]] = []
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None

    def _sample(self) -> None:
        previous = cpu_times()
        previous_wall = time.monotonic()
        previous_process = time.process_time()
        while not self.stop_event.wait(self.interval):
            now = time.monotonic()
            current = cpu_times()
            sample: dict[str, Any] = {"elapsed_seconds": now - self.started}
            if previous and current:
                total_delta = current[0] - previous[0]
                idle_delta = current[1] - previous[1]
                sample["system_cpu_percent"] = (100.0 * (total_delta - idle_delta) / total_delta) if total_delta > 0 else None
            try:
                sample["load_average_1"] = os.getloadavg()[0]
            except (AttributeError, OSError):
                sample["load_average_1"] = None
            try:
                with open("/proc/self/stat", encoding="ascii") as stream:
                    fields = stream.read().split()
                rss_pages = int(fields[23])
                page_size = os.sysconf("SC_PAGE_SIZE")
                sample["benchmark_process_rss_bytes"] = rss_pages * page_size
            except (OSError, ValueError, IndexError):
                sample["benchmark_process_rss_bytes"] = None
            process_now = time.process_time()
            elapsed = now - previous_wall
            sample["benchmark_process_cpu_percent"] = (100.0 * (process_now - previous_process) / elapsed) if elapsed > 0 else None
            self.samples.append(sample)
            previous, previous_wall, previous_process = current, now, process_now
        # Always collect a final interval so short workloads still get a CPU sample.
        now = time.monotonic()
        current = cpu_times()
        sample = {"elapsed_seconds": now - self.started}
        if previous and current:
            total_delta = current[0] - previous[0]
            idle_delta = current[1] - previous[1]
            sample["system_cpu_percent"] = (100.0 * (total_delta - idle_delta) / total_delta) if total_delta > 0 else None
        try:
            sample["load_average_1"] = os.getloadavg()[0]
        except (AttributeError, OSError):
            sample["load_average_1"] = None
        try:
            with open("/proc/self/stat", encoding="ascii") as stream:
                fields = stream.read().split()
            sample["benchmark_process_rss_bytes"] = int(fields[23]) * os.sysconf("SC_PAGE_SIZE")
        except (OSError, ValueError, IndexError):
            sample["benchmark_process_rss_bytes"] = None
        elapsed = now - previous_wall
        process_now = time.process_time()
        sample["benchmark_process_cpu_percent"] = (100.0 * (process_now - previous_process) / elapsed) if elapsed > 0 else None
        self.samples.append(sample)

    def __enter__(self) -> "ResourceSampler":
        self.started = time.monotonic()
        self.thread = threading.Thread(target=self._sample, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *_: Any) -> None:
        self.stop_event.set()
        if self.thread:
            self.thread.join()

    def summary(self) -> dict[str, Any]:
        cpu = [s["system_cpu_percent"] for s in self.samples if s.get("system_cpu_percent") is not None]
        loads = [s["load_average_1"] for s in self.samples if s.get("load_average_1") is not None]
        rss = [s["benchmark_process_rss_bytes"] for s in self.samples if s.get("benchmark_process_rss_bytes") is not None]
        process_cpu = [s["benchmark_process_cpu_percent"] for s in self.samples if s.get("benchmark_process_cpu_percent") is not None]
        return {
            "samples": len(self.samples),
            "client_system_cpu_percent_avg": statistics.mean(cpu) if cpu else None,
            "client_system_cpu_percent_max": max(cpu) if cpu else None,
            "client_load_average_1_avg": statistics.mean(loads) if loads else None,
            "client_load_average_1_max": max(loads) if loads else None,
            "benchmark_process_cpu_percent_avg": statistics.mean(process_cpu) if process_cpu else None,
            "benchmark_process_cpu_percent_max": max(process_cpu) if process_cpu else None,
            "benchmark_process_rss_bytes_max": max(rss) if rss else None,
            "sample_interval_seconds": self.interval,
            "raw_samples": self.samples,
        }


def time_op(interface: str, size: int, key: str, operation: str,
            payload_bytes: int, action: Callable[[], Any]) -> tuple[dict[str, Any], Any]:
    start = time.perf_counter_ns()
    result: Any = None
    error = ""
    try:
        result = action()
        ok = True
    except Exception as exc:  # Record per-operation failures and continue the bounded run.
        ok = False
        error = f"{type(exc).__name__}: {exc}"
    elapsed_ms = (time.perf_counter_ns() - start) / 1_000_000
    row = {
        "interface": interface,
        "size_bytes": size,
        "key": key,
        "operation": operation,
        "latency_ms": round(elapsed_ms, 6),
        "operation_rate_per_second": round(1000 / elapsed_ms, 6) if elapsed_ms else None,
        "payload_bytes": payload_bytes if ok else 0,
        "throughput_mib_per_second": round(payload_bytes / (elapsed_ms / 1000) / (1024**2), 6) if ok and payload_bytes and elapsed_ms else None,
        "success": ok,
        "verified": None,
        "error": error,
    }
    return row, result


def run_cycle(backend: Backend, interface: str, size: int, key: str,
              rows: list[dict[str, Any]] | None) -> None:
    original = payload_for(key, 1, size)
    updated = payload_for(key, 2, size)
    partial_length = max(1, size // 4)
    partial_offset = (size - partial_length) // 2
    partial_data = payload_for(key, 3, partial_length)
    partial_expected = (
        updated[:partial_offset]
        + partial_data
        + updated[partial_offset + partial_length:]
    )
    # Native range writes transfer only the patch. S3 emulates the same logical
    # patch with GET + PUT, so its payload count includes both full-object bodies.
    partial_transfer_bytes = 2 * size if interface == "s3" else partial_length
    operations: list[tuple[str, int, Callable[[], Any]]] = [
        ("create", size, lambda: backend.create(key, original)),
        ("read_after_create", size, lambda: backend.read(key, size)),
        ("update_overwrite", size, lambda: backend.update(key, updated)),
        ("read_after_update", size, lambda: backend.read(key, size)),
        ("update_partial", partial_transfer_bytes,
         lambda: backend.partial_update(key, partial_data, partial_offset)),
        ("read_after_partial_update", size, lambda: backend.read(key, size)),
        ("delete", 0, lambda: backend.delete(key)),
    ]
    try:
        for operation, transfer_bytes, action in operations:
            row, value = time_op(interface, size, key, operation, transfer_bytes, action)
            verified: bool | None = None
            if row["success"] and operation in {
                "read_after_create", "read_after_update", "read_after_partial_update"
            }:
                expected = {
                    "read_after_create": original,
                    "read_after_update": updated,
                    "read_after_partial_update": partial_expected,
                }[operation]
                verified = value == expected
                if not verified:
                    row["success"] = False
                    row["error"] = "Read content did not match expected payload"
            if row["success"] and operation == "delete":
                try:
                    verified = backend.is_absent(key)
                    if not verified:
                        row["success"] = False
                        row["error"] = "Delete returned successfully but the item still exists"
                except Exception as exc:
                    row["success"] = False
                    row["error"] = f"Delete verification failed: {type(exc).__name__}: {exc}"
            row["verified"] = verified
            if rows is not None:
                rows.append(row)
    finally:
        # If an operation failed or the process is interrupted mid-cycle, remove only
        # this run's unique key. Cleanup is deliberately not included in timings.
        backend.cleanup(key)


def summarize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, int, str], list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault((row["interface"], row["size_bytes"], row["operation"]), []).append(row)
    output = []
    for (interface, size, operation), group in sorted(groups.items()):
        good = [row for row in group if row["success"]]
        latencies = [row["latency_ms"] for row in good]
        elapsed_s = sum(latencies) / 1000
        byte_count = sum(row["payload_bytes"] for row in good)
        output.append({
            "interface": interface,
            "size_bytes": size,
            "operation": operation,
            "attempts": len(group),
            "successes": len(good),
            "errors": len(group) - len(good),
            "latency_ms_p50": percentile(latencies, 50),
            "latency_ms_p95": percentile(latencies, 95),
            "latency_ms_p99": percentile(latencies, 99),
            "latency_ms_mean": statistics.mean(latencies) if latencies else None,
            "operations_per_second_serial": len(good) / elapsed_s if elapsed_s else 0,
            "aggregate_mib_per_second": byte_count / elapsed_s / (1024**2) if elapsed_s else 0,
        })
    return output


def validate_cephfs_mount(path: Path) -> None:
    if not path.is_dir():
        raise RuntimeError(f"CephFS root is not a directory: {path}")
    try:
        import subprocess
        result = subprocess.run(["findmnt", "-n", "-o", "FSTYPE", "--target", str(path)],
                                check=True, capture_output=True, text=True)
        fstype = result.stdout.strip()
        if fstype not in {"ceph", "fuse.ceph", "fuse.ceph-fuse"}:
            raise RuntimeError(f"{path} is mounted as {fstype!r}, not CephFS; refusing to benchmark a local/other filesystem")
    except FileNotFoundError:
        if not os.path.ismount(path):
            raise RuntimeError(f"{path} is not a mount point (findmnt is unavailable to verify it)")


def build_backend(name: str, args: argparse.Namespace, run_id: str) -> Backend:
    if name == "cephfs":
        root = Path(args.cephfs_root).expanduser().resolve()
        validate_cephfs_mount(root)
        return CephFSBackend(root, run_id, not args.no_fsync)
    if name == "rados":
        return RadosBackend(args.ceph_conf, args.rados_id, args.rados_pool)
    if name == "s3":
        return S3Backend(args.s3_endpoint, args.s3_bucket, args.s3_region)
    raise ValueError(f"Unknown interface {name}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--interfaces", required=True, help="Comma-separated: cephfs,rados,s3")
    parser.add_argument("--sizes", type=parse_sizes, default=parse_sizes("4K,1M"), help="Comma-separated payload sizes, e.g. 4K,1M,16M")
    parser.add_argument("--objects", type=int, default=100, help="Create/read/update/delete cycles per size and interface (default: 100)")
    parser.add_argument("--warmup-objects", type=int, default=3, help="Unrecorded cycles before each measured case (default: 3)")
    parser.add_argument("--prefix", default="ceph-crud-bench", help="Test object/key prefix; use a dedicated test bucket/pool")
    parser.add_argument("--output-dir", default="ceph-benchmark-results", help="Directory for CSV and JSON output")
    parser.add_argument("--sample-interval", type=float, default=0.5, help="Client CPU/resource sampling interval in seconds")
    parser.add_argument("--no-fsync", action="store_true", help="Do not fsync CephFS file writes/deletes; default includes fsync for a durable-write variant")
    parser.add_argument("--cephfs-root", help="Mounted CephFS root, e.g. /mnt/legalai")
    parser.add_argument("--ceph-conf", default="/etc/ceph/ceph.conf", help="Ceph configuration file for librados")
    parser.add_argument("--rados-id", default="client.admin", help="Ceph identity for librados (prefer a restricted benchmark client)")
    parser.add_argument("--rados-pool", help="Existing dedicated RADOS test pool, e.g. thesis-rados-lab")
    parser.add_argument("--s3-endpoint", help="RGW endpoint URL, e.g. http://192.168.122.239:8080")
    parser.add_argument("--s3-bucket", help="Existing unversioned test bucket")
    parser.add_argument("--s3-region", default="default", help="S3 signing region (default: default)")
    args = parser.parse_args()

    if args.objects <= 0 or args.warmup_objects < 0 or args.sample_interval <= 0:
        parser.error("--objects must be positive; --warmup-objects nonnegative; --sample-interval positive")
    if not args.prefix or len(args.prefix) > 100 or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for ch in args.prefix):
        parser.error("--prefix must be 1–100 characters using only letters, numbers, dot, underscore, or hyphen")
    interfaces = [part.strip().lower() for part in args.interfaces.split(",") if part.strip()]
    if not interfaces or len(set(interfaces)) != len(interfaces) or any(x not in {"cephfs", "rados", "s3"} for x in interfaces):
        parser.error("--interfaces must contain unique values from cephfs,rados,s3")
    if "cephfs" in interfaces and not args.cephfs_root:
        parser.error("--cephfs-root is required when cephfs is selected")
    if "rados" in interfaces and not args.rados_pool:
        parser.error("--rados-pool is required when rados is selected")
    if "s3" in interfaces and not (args.s3_endpoint and args.s3_bucket):
        parser.error("--s3-endpoint and --s3-bucket are required when s3 is selected")

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    output_dir = Path(args.output_dir).expanduser()
    output_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    case_resources: list[dict[str, Any]] = []
    before = host_snapshot()
    started_at = datetime.now(timezone.utc).isoformat()
    print(f"Run {run_id}: interfaces={','.join(interfaces)}, sizes={args.sizes}, objects/size={args.objects}")
    print("This is a serial, bounded baseline. It measures CPU/load on this client host, not remote OSD/MDS/RGW hosts.")

    for interface in interfaces:
        backend = build_backend(interface, args, run_id)
        try:
            for size in args.sizes:
                print(f"Warm-up: {interface}, {size} bytes, {args.warmup_objects} cycles")
                for index in range(args.warmup_objects):
                    key = f"{args.prefix}-{run_id}-{interface}-{size}-warm-{index:06d}"
                    run_cycle(backend, interface, size, key, None)
                resource_before = host_snapshot()
                case_started = time.monotonic()
                sampler = ResourceSampler(args.sample_interval)
                with sampler:
                    for index in range(args.objects):
                        key = f"{args.prefix}-{run_id}-{interface}-{size}-{index:06d}"
                        run_cycle(backend, interface, size, key, rows)
                case_elapsed = time.monotonic() - case_started
                case_resources.append({
                    "interface": interface,
                    "size_bytes": size,
                    "objects": args.objects,
                    "elapsed_seconds": case_elapsed,
                    "host_before": resource_before,
                    "host_after": host_snapshot(),
                    "resource_summary": sampler.summary(),
                })
                print(f"Completed {interface} {size} bytes in {case_elapsed:.2f}s")
        finally:
            backend.close()

    ended_at = datetime.now(timezone.utc).isoformat()
    summary = summarize(rows)
    stem = f"ceph_crud_{run_id}"
    csv_path = output_dir / f"{stem}.csv"
    json_path = output_dir / f"{stem}.json"
    columns = ["interface", "size_bytes", "key", "operation", "latency_ms", "operation_rate_per_second",
               "payload_bytes", "throughput_mib_per_second", "success", "verified", "error"]
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    report = {
        "run_id": run_id,
        "started_at": started_at,
        "ended_at": ended_at,
        "host": platform.node(),
        "platform": platform.platform(),
        "configuration": {
            "interfaces": interfaces,
            "sizes_bytes": args.sizes,
            "objects_per_size": args.objects,
            "warmup_objects_per_size": args.warmup_objects,
            "serial": True,
            "cephfs_fsync": not args.no_fsync,
            "prefix": args.prefix,
            "rados_pool": args.rados_pool if "rados" in interfaces else None,
            "s3_bucket": args.s3_bucket if "s3" in interfaces else None,
            "s3_endpoint": args.s3_endpoint if "s3" in interfaces else None,
        },
        "client_host_before": before,
        "client_host_after": host_snapshot(),
        "case_resources": case_resources,
        "summary": summary,
        "operations": rows,
        "notes": [
            "Latency measures the individual API/syscall call; data comparison and delete absence checks are outside that operation's timer.",
            "read_after_create and read_after_update verify complete payload bytes.",
            "CPU, load average, and process RSS are sampled on the benchmark client only. Remote Ceph daemon CPU requires Prometheus/node-exporter or host-side sampling.",
            "The S3 bucket must be dedicated for testing and unversioned. Objects are uniquely prefixed and deleted during the run.",
            "Use a restricted Ceph client and a dedicated RADOS pool. The script does not create or delete pools/buckets.",
        ],
    }
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\nSummary")
    for item in summary:
        print(f"{item['interface']:6} {item['size_bytes']:>9} B {item['operation']:18} "
              f"n={item['successes']}/{item['attempts']} p50={item['latency_ms_p50']} ms "
              f"p95={item['latency_ms_p95']} ms p99={item['latency_ms_p99']} ms "
              f"ops/s={item['operations_per_second_serial']:.3f} MiB/s={item['aggregate_mib_per_second']:.3f}")
    print(f"\nCSV:  {csv_path.resolve()}\nJSON: {json_path.resolve()}")
    return 0 if all(row["success"] for row in rows) else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nInterrupted. Completed objects were cleaned up; an object being processed at interruption may need manual cleanup using the printed run ID/prefix.", file=sys.stderr)
        raise SystemExit(130)
