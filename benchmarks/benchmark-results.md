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

Results are grouped by interface below. All reported operation counts were 1,000 successful out of 1,000 attempts. The current CephFS and RADOS runs include full and partial updates. S3/RGW results are from its earlier run and do not yet include partial updates.

### CephFS

#### CephFS results with partial updates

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

#### CephFS operation charts

Labels: C = create, RC = read after create, U = full overwrite, RU = read after full overwrite, P = partial update, RP = read after partial update, D = delete.

```mermaid
xychart-beta
    title "CephFS mean latency by operation (ms)"
    x-axis ["C", "RC", "U", "RU", "P", "RP", "D"]
    y-axis "Milliseconds" 0 --> 14
    bar [11.902, 0.181, 5.088, 0.200, 6.932, 0.202, 10.015]
```

```mermaid
xychart-beta
    title "CephFS operations per second"
    x-axis ["C", "RC", "U", "RU", "P", "RP", "D"]
    y-axis "Operations per second" 0 --> 6000
    bar [84.020, 5525.991, 196.524, 5012.423, 144.253, 4947.941, 99.847]
```

```mermaid
xychart-beta
    title "CephFS payload throughput (MiB/s)"
    x-axis ["C", "RC", "U", "RU", "P", "RP", "D"]
    y-axis "MiB per second" 0 --> 22
    bar [0.328, 21.586, 0.768, 19.580, 0.141, 19.328, 0]
```

```mermaid
xychart-beta
    title "CephFS update mean latency (ms)"
    x-axis ["Full overwrite", "1 KiB partial"]
    y-axis "Milliseconds" 0 --> 8
    bar [5.088, 6.932]
```

```mermaid
xychart-beta
    title "CephFS update throughput (MiB/s)"
    x-axis ["Full overwrite", "1 KiB partial"]
    y-axis "MiB per second" 0 --> 1
    bar [0.768, 0.141]
```

#### CephFS client resources

This row reports the resource-monitor samples from the CephFS run only.

| **Samples** | **System CPU avg / max** | **Benchmark process CPU avg / max** | **1-minute load avg / max** | **Process RSS max** | **Available memory before / after** |
| --- | --- | --- | --- | --- | --- |
| 70 | 85.55% / 99.57% | 5.62% / 6.57% | 5.44 / 5.68 | 24.5 MiB | 9.13 / 9.48 GiB |

The CPU, load, and memory measurements are from the client laptop, not Ceph daemon hosts.

### RADOS

**Run ID:** `20261204T102105Z-c14d247c` · **Elapsed:** 27.82 seconds · **Pool:** `thesis-rados-lab` · **Client:** `client.bench`  
**Workload:** 4 KiB objects, 1 KiB partial range, 1,000 measured objects, one warm-up object. Every operation succeeded and read-back verification passed.

| Operation | Mean (ms) | p50 (ms) | p95 (ms) | p99 (ms) | ops/s | MiB/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Create | 5.219 | 4.271 | 10.346 | 16.288 | 191.590 | 0.748 |
| Read after create | 0.790 | 0.633 | 1.709 | 3.102 | 1265.325 | 4.943 |
| Full overwrite | 5.001 | 4.097 | 9.595 | 14.748 | 199.965 | 0.781 |
| Read after full overwrite | 0.793 | 0.636 | 1.590 | 3.046 | 1261.801 | 4.929 |
| Partial update (1 KiB range) | 4.863 | 3.996 | 9.531 | 14.462 | 205.619 | 0.201 |
| Read after partial update | 0.813 | 0.633 | 1.682 | 3.602 | 1230.318 | 4.806 |
| Delete | 4.753 | 3.835 | 9.510 | 14.990 | 210.398 | 0.000 |

#### RADOS charts

Operation labels: C = create, RC = read after create, U = full overwrite, RU = read after full overwrite, P = partial update, RP = read after partial update, D = delete.

```mermaid
xychart-beta
    title "RADOS mean latency by operation (ms)"
    x-axis ["C", "RC", "U", "RU", "P", "RP", "D"]
    y-axis "Milliseconds" 0 --> 6
    bar [5.219, 0.790, 5.001, 0.793, 4.863, 0.813, 4.753]
```

```mermaid
xychart-beta
    title "RADOS operations per second"
    x-axis ["C", "RC", "U", "RU", "P", "RP", "D"]
    y-axis "Operations per second" 0 --> 1400
    bar [191.590, 1265.325, 199.965, 1261.801, 205.619, 1230.318, 210.398]
```

```mermaid
xychart-beta
    title "RADOS payload throughput (MiB/s)"
    x-axis ["C", "RC", "U", "RU", "P", "RP", "D"]
    y-axis "MiB per second" 0 --> 6
    bar [0.748, 4.943, 0.781, 4.929, 0.201, 4.806, 0]
```

#### RADOS client resources

| Samples | System CPU avg / max | Benchmark process CPU avg / max | 1-minute load avg / max | Process RSS max | Available memory before / after |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 56 | 79.06% / 93.16% | 8.86% / 10.22% | 7.05 / 7.57 | 44.6 MiB | 8.95 / 9.01 GiB |

In this run, RADOS partial-update mean latency was slightly lower than the full-overwrite mean (4.863 ms versus 5.001 ms). The test measures a 1 KiB range write through the native object API; this is one workload/run and should not be generalized beyond this setup.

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

### Cross-interface arithmetic averages

These arithmetic averages use the current CephFS and RADOS partial-update runs plus the S3/RGW full-overwrite run. Each available interface run contributes equally. The earlier CephFS baseline and failed RADOS delete attempt are excluded.

| Operation | Mean latency (ms) | Average p50 (ms) | Average p95 (ms) | Average p99 (ms) | Average ops/s | Average MiB/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Create | 10.152 | 8.846 | 16.407 | 27.987 | 116.869 | 0.457 |
| Read after create | 2.671 | 2.415 | 4.014 | 6.681 | 2311.105 | 9.028 |
| Full overwrite | 9.426 | 8.238 | 15.367 | 26.290 | 150.490 | 0.588 |
| Read after full overwrite | 2.680 | 2.424 | 3.944 | 7.227 | 2138.702 | 8.354 |
| Partial update | 5.898 | 4.984 | 10.403 | 19.159 | 174.936 | 0.171 |
| Read after partial update | 0.507 | 0.406 | 0.996 | 2.125 | 3089.130 | 12.067 |
| Delete | 9.221 | 8.059 | 14.724 | 26.035 | 129.264 | 0.000 |

Partial-update rows average only CephFS and RADOS because S3/RGW has not yet been rerun with partial updates. Percentile columns are arithmetic averages of interface-level percentiles, not percentiles calculated from pooled samples. Treat all cross-interface values as descriptive summaries because the interfaces use different clients and protocols.

## What the results tell us

- **CephFS:** In this run, the 1 KiB partial write took longer on average than its 4 KiB full overwrite. This is a single run under high system load, so treat the difference as preliminary. The read latencies may include client-side caching.
- **RADOS:** The native object interface completed all operations successfully. Its partial update was slightly faster on average than its full overwrite in this run; S3/RGW partial updates have not yet been measured.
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
