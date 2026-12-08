# Ceph CRUD benchmark

For reusable images and disposable benchmark containers, see [Running with Docker](DOCKER.md).

`ceph_crud_benchmark.py` runs a bounded, serial CRUD workload against CephFS, native RADOS, and S3 through RGW. Each test item follows this sequence:

1. Create a new file/object.
2. Read and verify the original payload.
3. Overwrite it with a different payload.
4. Read and verify the updated payload.
5. Delete it and verify that it is absent.

The script writes a CSV with each timed operation and a JSON report with summaries, CPU/load samples, and host memory snapshots. It records CPU utilization and load on the machine running the script. It does not collect CPU utilization from the OSD VMs.

## Requirements

- Python 3.10 or later on Linux.
- CephFS mounted on the machine running the script.
- The Ceph Python `rados` binding and an identity with read/write access to the existing test pool, if running RADOS.
- `boto3` and an RGW test user if running S3: `python3 -m pip install boto3`.
- An existing, unversioned test bucket for S3. The script does not create buckets or pools.

Use a restricted CephX identity and a dedicated test pool. The script uses a unique run ID in every object/file name, cleans up each item after its measured delete, and never removes pools or buckets. If interrupted, the run ID is printed so any leftover keys can be found and removed.

Replace `client.bench` in the example with the name of a restricted CephX identity that already exists and whose keyring is available through the selected Ceph config. The script does not create identities or change Ceph permissions.

## Example

Set the S3 test credentials in your local shell environment, then run from the repository root:

```bash
export AWS_ACCESS_KEY_ID='your-test-access-key'
export AWS_SECRET_ACCESS_KEY='your-test-secret-key'

python3 benchmarks/ceph_crud_benchmark.py \
  --interfaces cephfs,rados,s3 \
  --cephfs-root /mnt/legalai \
  --rados-pool thesis-rados-lab \
  --rados-id client.bench \
  --ceph-conf /etc/ceph/ceph.conf \
  --s3-endpoint http://192.168.122.239:8080 \
  --s3-bucket YOUR_UNVERSIONED_TEST_BUCKET \
  --sizes 4K,1M \
  --objects 100
```

Omit any interface and its flags to run only the interfaces you have ready. For example, CephFS only:

```bash
python3 benchmarks/ceph_crud_benchmark.py \
  --interfaces cephfs \
  --cephfs-root /mnt/legalai \
  --sizes 4K,1M \
  --objects 100
```

The script fsyncs CephFS writes and file deletion by default. `--no-fsync` disables that behavior for a separate buffered-write comparison. Three warm-up object cycles run before each measured size/interface case by default; change this with `--warmup-objects`.

The output directory defaults to `ceph-benchmark-results/`. Each run writes a CSV and JSON file there. For each case, JSON includes average and maximum client system CPU percentage, process CPU percentage, one-minute load average, and process RSS. CPU/load sampling uses a 0.5-second interval by default (`--sample-interval`).

The run is serial and intended as a low-load baseline. It measures the native API call or filesystem syscall latency; payload comparison and delete-absence verification happen outside that operation's timer. Remote OSD/MDS/RGW CPU requires monitoring those hosts separately, such as with node-exporter/Prometheus.
