# Ceph Interface Benchmark Results

**Experiment date:** 4 December 2026  
**Repository benchmark tool:** [`benchmarks/ceph_crud_benchmark.py`](./ceph_crud_benchmark.py)  
**Run style:** Serial, bounded baseline  
**Status:** CephFS, RADOS, and S3/RGW tested. RBD/block storage has not yet been tested.

## Purpose

This experiment compares basic create, read, overwrite, and delete behavior through three Ceph interfaces:

- **CephFS:** POSIX file operations through the Linux kernel CephFS client.
- **RADOS:** Native object operations through librados.
- **S3/RGW:** Object operations through the S3-compatible HTTP API served by RADOS Gateway.

Each valid run used 4 KiB payloads, one warm-up object, and 1,000 measured objects. The benchmark ran serially from the client laptop.

## How to read the measurements

- **Mean latency** is the arithmetic mean across successful operations.
- **p50, p95, and p99 latency** are the median and the 95th/99th percentile operation latency.
- **ops/s** and **MiB/s** are the benchmark's reported aggregate rates for that operation.
- Read operations are named by the state being read: `read_after_create` verifies a newly created object; `read_after_update` verifies the overwritten object.
- The script verifies read contents and confirms deletion. Latencies represent the timed operation; verification work is outside the individual operation timing.

## Results

Results are grouped by interface below. All reported operation counts were 1,000 successful out of 1,000 attempts. The original interface runs used 4 KiB objects and one warm-up object. CephFS also has a later run that added a 1 KiB partial update; it is shown separately because it was a different run. RADOS and S3/RGW partial updates remain unmeasured.

### CephFS

#### Baseline run

**Run ID:** `20261204T002008Z-35c8158d` · **Elapsed:** 27.77 seconds · **Mount:** `/mnt/ceph-benchmark`

| Operation | Mean (ms) | p50 (ms) | p95 (ms) | p99 (ms) | ops/s | MiB/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Create | 12.076 | 10.438 | 21.807 | 35.862 | 82.810 | 0.323 |
| Read after create | 0.165 | 0.148 | 0.243 | 0.480 | 6078.487 | 23.744 |
| Full overwrite | 5.099 | 4.032 | 9.521 | 16.762 | 196.102 | 0.766 |
| Read after full overwrite | 0.167 | 0.150 | 0.300 | 0.574 | 5986.544 | 23.385 |
| Delete | 9.913 | 8.510 | 18.459 | 28.663 | 100.873 | 0.000 |

#### Baseline charts

Operation labels: C = create, RC = read after create, U = full overwrite, RU = read after overwrite, D = delete.

```mermaid
xychart-beta
    title "CephFS baseline mean latency (ms)"
    x-axis ["C", "RC", "U", "RU", "D"]
    y-axis "Milliseconds" 0 --> 15
    bar [12.076, 0.165, 5.099, 0.167, 9.913]
```

```mermaid
xychart-beta
    title "CephFS baseline operations per second"
    x-axis ["C", "RC", "U", "RU", "D"]
    y-axis "Operations per second" 0 --> 6500
    bar [82.810, 6078.487, 196.102, 5986.544, 100.873]
```

```mermaid
xychart-beta
    title "CephFS baseline payload throughput (MiB/s)"
    x-axis ["C", "RC", "U", "RU", "D"]
    y-axis "MiB per second" 0 --> 25
    bar [0.323, 23.744, 0.766, 23.385, 0]
```

#### Baseline client resources

Client-side samples were taken every 0.5 seconds. These do not measure CPU or memory on Ceph daemons.

| Samples | System CPU avg / max | Benchmark process CPU avg / max | 1-minute load avg / max | Process RSS max | Available memory before / after |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 56 | 80.94% / 94.72% | 4.85% / 6.18% | 6.58 / 6.86 | 23.3 MiB | 11.71 / 11.68 GiB |

#### Partial-update follow-up

**Run ID:** `20261204T095228Z-975f6b88` · **Elapsed:** 34.99 seconds · **Workload:** 4 KiB files, 1 KiB partial range, 1,000 measured objects, one warm-up, fsync enabled.

| Operation | Mean (ms) | p50 (ms) | p95 (ms) | p99 (ms) | ops/s | MiB/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Create | 11.902 | 10.228 | 19.548 | 32.188 | 84.020 | 0.328 |
| Read after create | 0.181 | 0.172 | 0.230 | 0.430 | 5525.991 | 21.586 |
| Full overwrite | 5.088 | 4.288 | 8.293 | 19.283 | 196.524 | 0.768 |
| Read after full overwrite | 0.200 | 0.174 | 0.261 | 0.576 | 5012.423 | 19.580 |
| Partial update (1 KiB range) | 6.932 | 5.971 | 11.276 | 23.856 | 144.253 | 0.141 |
| Read after partial update | 0.202 | 0.180 | 0.310 | 0.648 | 4947.941 | 19.328 |
| Delete | 10.015 | 8.746 | 16.050 | 28.219 | 99.847 | 0.000 |

Every operation succeeded and read-back verification passed. In this run the partial write mean was about 36% higher than the full overwrite mean. This is one run under high client CPU load, so treat the difference as preliminary.

```mermaid
xychart-beta
    title "CephFS follow-up update mean latency (ms)"
    x-axis ["Full overwrite", "1 KiB partial"]
    y-axis "Milliseconds" 0 --> 8
    bar [5.088, 6.932]
```

```mermaid
xychart-beta
    title "CephFS follow-up update throughput (MiB/s)"
    x-axis ["Full overwrite", "1 KiB partial"]
    y-axis "MiB per second" 0 --> 1
    bar [0.768, 0.141]
```

#### Partial-update follow-up client resources

| Samples | System CPU avg / max | Benchmark process CPU avg / max | 1-minute load avg / max | Process RSS max | Available memory before / after |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 70 | 85.55% / 99.57% | 5.62% / 6.57% | 5.44 / 5.68 | 24.5 MiB | 9.13 / 9.48 GiB |

The laptop's system CPU was heavily used during both CephFS runs. This system-wide metric includes background processes; the benchmark-process CPU figure is specific to the script.

### RADOS

**Run ID:** `20261204T010445Z-6dc9b5f1` · **Elapsed:** 22.81 seconds · **Pool:** `thesis-rados-lab` · **Client:** `client.bench`

| Operation | Mean (ms) | p50 (ms) | p95 (ms) | p99 (ms) | ops/s | MiB/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Create | 5.449 | 4.289 | 12.043 | 21.441 | 183.530 | 0.717 |
| Read after create | 0.845 | 0.575 | 2.019 | 4.624 | 1183.245 | 4.622 |
| Full overwrite | 5.300 | 4.023 | 10.751 | 21.235 | 188.692 | 0.737 |
| Read after full overwrite | 0.783 | 0.583 | 1.594 | 3.627 | 1276.729 | 4.987 |
| Delete | 4.774 | 3.717 | 9.734 | 14.820 | 209.466 | 0.000 |

#### RADOS charts

Operation labels: C = create, RC = read after create, U = full overwrite, RU = read after overwrite, D = delete.

```mermaid
xychart-beta
    title "RADOS mean latency (ms)"
    x-axis ["C", "RC", "U", "RU", "D"]
    y-axis "Milliseconds" 0 --> 6
    bar [5.449, 0.845, 5.300, 0.783, 4.774]
```

```mermaid
xychart-beta
    title "RADOS operations per second"
    x-axis ["C", "RC", "U", "RU", "D"]
    y-axis "Operations per second" 0 --> 1400
    bar [183.530, 1183.245, 188.692, 1276.729, 209.466]
```

```mermaid
xychart-beta
    title "RADOS payload throughput (MiB/s)"
    x-axis ["C", "RC", "U", "RU", "D"]
    y-axis "MiB per second" 0 --> 6
    bar [0.717, 4.622, 0.737, 4.987, 0]
```

#### RADOS client resources

| Samples | System CPU avg / max | Benchmark process CPU avg / max | 1-minute load avg / max | Process RSS max | Available memory before / after |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 46 | 80.82% / 100.00% | 7.73% / 9.38% | 6.04 / 6.23 | 43.4 MiB | 11.85 / 11.89 GiB |

The corrected RADOS run had 1,000/1,000 successful operations. Partial-update measurements have not yet been collected for RADOS.

### S3/RGW

**Run ID:** `20261204T091600Z-fd0b041d` · **Elapsed:** 69.34 seconds · **Bucket:** `mayembe-ceph-crud-20261204` · **Endpoint:** `http://192.168.122.239:8080`

| Operation | Mean (ms) | p50 (ms) | p95 (ms) | p99 (ms) | ops/s | MiB/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Create | 13.334 | 12.039 | 19.326 | 35.484 | 74.996 | 0.293 |
| Read after create | 7.042 | 6.441 | 10.102 | 16.511 | 141.999 | 0.555 |
| Full overwrite | 18.188 | 16.330 | 28.213 | 44.839 | 54.982 | 0.215 |
| Read after full overwrite | 7.048 | 6.461 | 9.982 | 18.058 | 141.882 | 0.554 |
| Delete | 12.895 | 11.597 | 18.614 | 34.896 | 77.547 | 0.000 |

#### S3/RGW charts

Operation labels: C = create, RC = read after create, U = full overwrite, RU = read after overwrite, D = delete.

```mermaid
xychart-beta
    title "S3/RGW mean latency (ms)"
    x-axis ["C", "RC", "U", "RU", "D"]
    y-axis "Milliseconds" 0 --> 20
    bar [13.334, 7.042, 18.188, 7.048, 12.895]
```

```mermaid
xychart-beta
    title "S3/RGW operations per second"
    x-axis ["C", "RC", "U", "RU", "D"]
    y-axis "Operations per second" 0 --> 160
    bar [74.996, 141.999, 54.982, 141.882, 77.547]
```

```mermaid
xychart-beta
    title "S3/RGW payload throughput (MiB/s)"
    x-axis ["C", "RC", "U", "RU", "D"]
    y-axis "MiB per second" 0 --> 0.6
    bar [0.293, 0.555, 0.215, 0.554, 0]
```

#### S3/RGW client resources

| Samples | System CPU avg / max | Benchmark process CPU avg / max | 1-minute load avg / max | Process RSS max | Available memory before / after |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 139 | 79.36% / 99.70% | 28.37% / 31.89% | 3.65 / 4.08 | 53.4 MiB | 10.63 / 10.57 GiB |

The S3/RGW run included HTTP API work and had higher benchmark-process CPU than the other interface runs. Partial-update measurements have not yet been collected for S3/RGW.

## What the results tell us

- **CephFS:** The baseline run's read latencies were very low, which may include client-side caching. The follow-up's 1 KiB partial write took longer on average than its 4 KiB full overwrite, but this is a single run under high system load.
- **RADOS:** The native object interface completed its operations successfully and had lower mean write/delete latency than the S3/RGW run in this setup. These results don't include partial updates yet.
- **S3/RGW:** Operations include the HTTP/RGW path. Full overwrite and read latencies were higher than the native RADOS run in this setup; S3/RGW partial updates have not yet been tested.

## How update was implemented

The benchmark measures a full overwrite by writing a different payload to the same file/object/key, then reading it back to verify the new value. The read-back comparison is outside the update timer.

| Interface | Full overwrite action | Meaning |
| --- | --- | --- |
| CephFS | Open existing file with `r+b`, seek to byte 0, write replacement payload, truncate to its length, flush, and call `fsync` when enabled. | Replaces the file contents using filesystem calls. |
| RADOS | Call `Ioctx.write_full(key, updated_payload)` on the existing object name. | Replaces the entire object value. |
| S3/RGW | Call `PutObject` to the same bucket and key with the replacement payload. The test bucket was unversioned. | Replaces the current value at that key. |

The full-overwrite operation measures replacing the whole value, not a standardized partial-update primitive.

### Partial updates

The benchmark's `update_partial` operation writes one quarter of each object (at least one byte), around the middle of the object. For the 4 KiB objects here, the patch is 1 KiB. It then verifies the complete object with a `read_after_partial_update` operation, checking both the changed range and the unchanged surrounding bytes.

| Interface | Partial update action | Measured cost |
| --- | --- | --- |
| CephFS | Seek to the patch offset in the existing file and write only the patch bytes; flush and call `fsync` when enabled. | Offset write syscall path and configured fsync. |
| RADOS | Write only the patch bytes to the existing object at the selected offset. | Native librados range write. |
| S3/RGW | GET the full object, patch the requested range client-side, then PUT the full object to the same key. | Both HTTP requests and full-object payload transfer; S3/RGW has no in-place partial write in this benchmark. |

For MiB/s accounting, CephFS and RADOS count the patch bytes; S3/RGW counts the full object body received plus the full object body sent. The update timer includes the full S3/RGW GET-plus-PUT read-modify-write sequence. The later verification read is timed as its own operation.

## Step-by-step experiment process

### 1. Confirm cluster health and daemons

Before benchmarking, check that the cluster is available and record its state:

```bash
sudo cephadm shell -- ceph -s
sudo cephadm shell -- ceph health detail
sudo cephadm shell -- ceph orch ps --refresh
```

The cluster reported `HEALTH_OK` before these benchmark runs, with monitors, manager, MDS, OSDs, and RGW running. Earlier failed manager and MDS daemon instances had been restarted before testing.

### 2. Prepare the CephFS mount

Create the mount directory and mount the CephFS subdirectory used for the benchmark:

```bash
sudo mkdir -p /mnt/ceph-benchmark
sudo mount -t ceph \
  legalai@36324603-daea-11f1-88df-482ae32f12df.cephfs=/legal-corpus \
  /mnt/ceph-benchmark
```

Confirm that the target is actually CephFS (and not a local filesystem):

```bash
findmnt --mountpoint /mnt/ceph-benchmark -o TARGET,SOURCE,FSTYPE
```

The reported filesystem type was `ceph`.

### 3. Prepare native RADOS access

The RADOS test used the `thesis-rados-lab` pool and CephX identity `client.bench`, with the client config at `/etc/ceph/ceph.conf` and a readable keyring at the standard client keyring path. The identity needs monitor read access and read/write access to the benchmark pool. Do not put keyring contents or secret keys into this repository.

### 4. Prepare S3/RGW access

The S3 test used the RGW endpoint `http://192.168.122.239:8080`, a dedicated S3 benchmark user, and the bucket `mayembe-ceph-crud-20261204`. Credentials were supplied locally to the test environment and are intentionally omitted here. The bucket was checked to be unversioned before benchmarking so deletes had the expected semantics.

### 5. Activate the Python environment and dependencies

From the repository, activate the environment prepared for the benchmark and install the dependencies listed by the project instructions. RADOS runs require the Python `rados` binding; S3 runs require `boto3` and `botocore`. Keep credentials out of shell history and source control.

### 6. Run the CephFS test

```bash
python3 benchmarks/ceph_crud_benchmark.py \
  --interfaces cephfs \
  --cephfs-root /mnt/ceph-benchmark \
  --sizes 4K \
  --objects 1000 \
  --warmup-objects 1
```

### 7. Run the RADOS test

```bash
python3 benchmarks/ceph_crud_benchmark.py \
  --interfaces rados \
  --rados-pool thesis-rados-lab \
  --rados-id client.bench \
  --ceph-conf /etc/ceph/ceph.conf \
  --sizes 4K \
  --objects 1000 \
  --warmup-objects 1
```

### 8. Run the S3/RGW test

Set the S3 credentials in the local environment using the variable names expected by the script (do not commit them), then run:

```bash
python3 benchmarks/ceph_crud_benchmark.py \
  --interfaces s3 \
  --s3-endpoint http://192.168.122.239:8080 \
  --s3-bucket mayembe-ceph-crud-20261204 \
  --s3-region us-east-1 \
  --sizes 4K \
  --objects 1000 \
  --warmup-objects 1
```

### 9. Save and review the outputs

For each run, the script prints a summary and writes CSV and JSON files to `ceph-benchmark-results/`. Keep those artifacts with the experiment records. Review the success counts before using any latency numbers. Record the run ID, workload, cluster health, CPU/load, and memory context alongside the results.

## Failed RADOS trial and correction

An earlier RADOS run (`20261204T004302Z-31608fba`) reported 0/1000 successful deletes because the script called the unsupported method `Ioctx.remove`. That run is excluded from the results table. The code was corrected to call `Ioctx.remove_object`; the objects created by the failed run were then identified from its CSV and removed with a scoped cleanup. The corrected RADOS run listed above had 1000/1000 successful deletes.

## Limitations and next test

These were serial 4 KiB workloads on a small lab cluster, run from a client laptop under high background CPU use. CephFS, librados, and S3/RGW expose different semantics and protocol stacks, so their numbers are informative for this setup but are not a universal apples-to-apples ranking. The current runs do not report server-side daemon CPU or memory. Repeat runs with lower client load and multiple trials would help establish variability. RBD/block storage has not yet been tested.
