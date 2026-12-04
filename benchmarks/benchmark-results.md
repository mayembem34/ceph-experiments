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

All latencies are in milliseconds. Throughput is shown as operations per second and MiB per second.

| Interface | Operation | Successful | Mean | p50 | p95 | p99 | ops/s | MiB/s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CephFS | Create | 1000/1000 | 12.076 | 10.438 | 21.807 | 35.862 | 82.810 | 0.323 |
| CephFS | Read after create | 1000/1000 | 0.165 | 0.148 | 0.243 | 0.480 | 6078.487 | 23.744 |
| CephFS | Update overwrite | 1000/1000 | 5.099 | 4.032 | 9.521 | 16.762 | 196.102 | 0.766 |
| CephFS | Read after update | 1000/1000 | 0.167 | 0.150 | 0.300 | 0.574 | 5986.544 | 23.385 |
| CephFS | Delete | 1000/1000 | 9.913 | 8.510 | 18.459 | 28.663 | 100.873 | 0.000 |
| RADOS | Create | 1000/1000 | 5.449 | 4.289 | 12.043 | 21.441 | 183.530 | 0.717 |
| RADOS | Read after create | 1000/1000 | 0.845 | 0.575 | 2.019 | 4.624 | 1183.245 | 4.622 |
| RADOS | Update overwrite | 1000/1000 | 5.300 | 4.023 | 10.751 | 21.235 | 188.692 | 0.737 |
| RADOS | Read after update | 1000/1000 | 0.783 | 0.583 | 1.594 | 3.627 | 1276.729 | 4.987 |
| RADOS | Delete | 1000/1000 | 4.774 | 3.717 | 9.734 | 14.820 | 209.466 | 0.000 |
| S3/RGW | Create | 1000/1000 | 13.334 | 12.039 | 19.326 | 35.484 | 74.996 | 0.293 |
| S3/RGW | Read after create | 1000/1000 | 7.042 | 6.441 | 10.102 | 16.511 | 141.999 | 0.555 |
| S3/RGW | Update overwrite | 1000/1000 | 18.188 | 16.330 | 28.213 | 44.839 | 54.982 | 0.215 |
| S3/RGW | Read after update | 1000/1000 | 7.048 | 6.461 | 9.982 | 18.058 | 141.882 | 0.554 |
| S3/RGW | Delete | 1000/1000 | 12.895 | 11.597 | 18.614 | 34.896 | 77.547 | 0.000 |

### Bar charts

The operation labels use these prefixes: **FS** = CephFS, **R** = RADOS, **S3** = S3/RGW; **C** = create, **RC** = read after create, **U** = update overwrite, **RU** = read after update, **D** = delete. Values are ordered to match the labels. Separate charts are used because latency and throughput have different units and ranges.

#### Mean latency (ms)

```mermaid
xychart-beta
    title "Mean latency by interface and operation (ms)"
    x-axis ["FS-C", "FS-RC", "FS-U", "FS-RU", "FS-D", "R-C", "R-RC", "R-U", "R-RU", "R-D", "S3-C", "S3-RC", "S3-U", "S3-RU", "S3-D"]
    y-axis "Milliseconds" 0 --> 20
    bar [12.076, 0.165, 5.099, 0.167, 9.913, 5.449, 0.845, 5.300, 0.783, 4.774, 13.334, 7.042, 18.188, 7.048, 12.895]
```

#### Throughput (operations per second)

```mermaid
xychart-beta
    title "Operation throughput (ops/s)"
    x-axis ["FS-C", "FS-RC", "FS-U", "FS-RU", "FS-D", "R-C", "R-RC", "R-U", "R-RU", "R-D", "S3-C", "S3-RC", "S3-U", "S3-RU", "S3-D"]
    y-axis "Operations per second" 0 --> 6500
    bar [82.810, 6078.487, 196.102, 5986.544, 100.873, 183.530, 1183.245, 188.692, 1276.729, 209.466, 74.996, 141.999, 54.982, 141.882, 77.547]
```

#### Payload throughput (MiB/s)

```mermaid
xychart-beta
    title "Payload throughput (MiB/s)"
    x-axis ["FS-C", "FS-RC", "FS-U", "FS-RU", "FS-D", "R-C", "R-RC", "R-U", "R-RU", "R-D", "S3-C", "S3-RC", "S3-U", "S3-RU", "S3-D"]
    y-axis "MiB per second" 0 --> 25
    bar [0.323, 23.744, 0.766, 23.385, 0, 0.717, 4.622, 0.737, 4.987, 0, 0.293, 0.555, 0.215, 0.554, 0]
```

## Client resource measurements

These are client-laptop measurements sampled about every 0.5 seconds. They do not measure CPU or memory on Ceph OSD, MDS, or RGW hosts.

| Run | Samples | System CPU avg / max | Benchmark process CPU avg / max | 1-minute load avg / max | Process RSS max | Available memory before / after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CephFS | 56 | 80.94% / 94.72% | 4.85% / 6.18% | 6.58 / 6.86 | 23.3 MiB | 11.71 / 11.68 GiB |
| RADOS | 46 | 80.82% / 100.00% | 7.73% / 9.38% | 6.04 / 6.23 | 43.4 MiB | 11.85 / 11.89 GiB |
| S3/RGW | 139 | 79.36% / 99.70% | 28.37% / 31.89% | 3.65 / 4.08 | 53.4 MiB | 10.63 / 10.57 GiB |

System CPU and load were already high across these runs. This background client load may have affected the results, so treat them as initial measurements rather than a controlled final comparison.

## What each test tells us

### CephFS

The CephFS kernel client completed every operation successfully. File creation and deletion took longer than the reads and overwrite in this run. The very low read latency is consistent with client-side caching being involved; it should not be read as a direct measure of uncached storage latency. The run exercised filesystem semantics, including file creation, reading, overwriting, and removal on the mounted CephFS path.

### RADOS

The native librados test also completed all 1,000 operations successfully after correcting the delete method. It showed lower mean create, update, and delete latency than the CephFS and S3/RGW runs in this particular setup. RADOS reads were slower than CephFS reads, but these paths use different clients, protocols, and caching behavior. This is a useful baseline for direct object access through the Ceph API.

### S3/RGW

The S3/RGW test completed all operations successfully through the HTTP S3-compatible endpoint. Reads and writes had higher latency than the native RADOS run, with overwrite the slowest operation. This is expected to include the RGW and HTTP/API path in addition to object storage work. The benchmark process CPU was also higher during this run, and the laptop's system CPU was busy, so the numbers should be repeated under lower and more consistent client load before drawing strong conclusions.

## How update was implemented

The benchmark measures an **overwrite** as its update operation. It first creates an object/file with an original 4 KiB payload, then writes a different 4 KiB payload to the same name/key. It subsequently reads the item and checks that the new payload is present. This represents replacing the whole stored value; it does not measure a partial or byte-range update.

The interfaces expose different APIs, so the overwrite is implemented in each interface's normal way:

| Interface | Update action used by the benchmark | What it means |
| --- | --- | --- |
| CephFS | Opens the existing file with `r+b`, seeks to byte 0, writes the replacement payload, truncates to the new length, flushes, and calls `fsync` when enabled. | Replaces the file contents in place through ordinary filesystem calls. |
| RADOS | Calls `Ioctx.write_full(key, updated_payload)` on the existing object name. | Replaces the entire object value with the supplied payload. |
| S3/RGW | Calls `PutObject` for the same bucket and key with the replacement payload. The test bucket was unversioned. | Stores the new value at the same S3 key, replacing its current contents. |

The operation is timed as a whole API/syscall action. Read-back and payload comparison happen afterward and are not included in the update latency. Thus, the results compare full-value overwrite paths, not a standardized partial-update primitive shared across all three interfaces.

## Partial-update measurement added

The benchmark script now performs an additional partial update immediately after the full overwrite and its read-back verification. The default patch is one quarter of each object (at least one byte), placed around the middle of the object. For the 4 KiB runs in this report, that means a 1 KiB patch. A second read-back verifies that the patched range changed as expected and all bytes outside the range remained as they were after the full overwrite.

| Interface | Partial-update implementation | What the reported cost includes |
| --- | --- | --- |
| CephFS | Seek to the patch offset in the existing file and write only the patch bytes; flush and fsync when enabled. | The offset write syscall path and configured fsync. |
| RADOS | Write only the patch bytes to the existing object at the selected offset. | The native librados range write. |
| S3/RGW | GET the full object, replace the selected range client-side, then PUT the full object to the same key. | Both HTTP requests and transfer of the full object in and out. This is a read-modify-write emulation, not an in-place S3 partial write. |

The operation is recorded as `update_partial`; its verification is recorded separately as `read_after_partial_update`. For MiB/s accounting, CephFS and RADOS count the patch bytes, while S3/RGW counts the full object body received plus the full object body sent. This makes the S3/RGW figure reflect its extra data movement. Latency includes the entire update action, including GET plus PUT for S3/RGW, while read-back verification is outside the update timing.

**Partial-update result status:** The CephFS follow-up run below includes partial-update measurements. RADOS and S3/RGW have not yet been rerun with the updated script. The original cross-interface table and charts above remain the earlier full-overwrite baseline; the follow-up is reported separately so results from different runs are not mixed.

### CephFS partial-update follow-up

**Run ID:** `20261204T095228Z-975f6b88`  
**Workload:** 4 KiB objects, 1,000 measured objects, one warm-up object, serial execution, CephFS fsync enabled.  
**Elapsed:** 34.99 seconds.  
**Validation:** 1,000/1,000 successes for every operation; all read-back checks passed and all deletes were verified.

| Operation | Mean (ms) | p50 (ms) | p95 (ms) | p99 (ms) | ops/s | MiB/s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Create | 11.902 | 10.228 | 19.548 | 32.188 | 84.020 | 0.328 |
| Read after create | 0.181 | 0.172 | 0.230 | 0.430 | 5525.991 | 21.586 |
| Full overwrite | 5.088 | 4.288 | 8.293 | 19.283 | 196.524 | 0.768 |
| Read after full overwrite | 0.200 | 0.174 | 0.261 | 0.576 | 5012.423 | 19.580 |
| Partial update (1 KiB range) | 6.932 | 5.971 | 11.276 | 23.856 | 144.253 | 0.141 |
| Read after partial update | 0.202 | 0.180 | 0.310 | 0.648 | 4947.941 | 19.328 |
| Delete | 10.015 | 8.746 | 16.050 | 28.219 | 99.847 | 0.000 |

In this run, the 1 KiB partial write took a mean of 6.932 ms, about 36% longer than the 4 KiB full overwrite (5.088 ms). The partial update sends fewer logical bytes, but it still has to open the existing file and perform the write at an offset; the MiB/s figure reflects the 1 KiB patch size. This is one run under a heavily loaded client, so it is an initial observation rather than a definitive performance difference.

#### Update latency comparison in this follow-up run

```mermaid
xychart-beta
    title "CephFS update mean latency (ms)"
    x-axis ["Full overwrite", "1 KiB partial update"]
    y-axis "Milliseconds" 0 --> 8
    bar [5.088, 6.932]
```

#### Update throughput comparison in this follow-up run

```mermaid
xychart-beta
    title "CephFS update throughput"
    x-axis ["Full overwrite", "1 KiB partial update"]
    y-axis "MiB per second" 0 --> 1
    bar [0.768, 0.141]
```

Client resource samples were taken every 0.5 seconds on the laptop, not on the Ceph daemons:

| Samples | System CPU avg / max | Benchmark process CPU avg / max | 1-minute load avg / max | Process RSS max | Available memory before / after |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 70 | 85.55% / 99.57% | 5.62% / 6.57% | 5.44 / 5.68 | 24.5 MiB | 9.13 / 9.48 GiB |

System CPU remained very high during the run, while the benchmark process itself averaged 5.62%. Background activity on the client may therefore have influenced operation latency.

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
