#!/usr/bin/env bash
set -euo pipefail
[[ -f /run/lab-ready ]] || { echo 'Lab is not ready' >&2; exit 1; }
readarray -t keys < <(python3 -c 'import json; k=json.load(open("/run/lab-s3.json"))["keys"][0]; print(k["access_key"]); print(k["secret_key"])')
export AWS_ACCESS_KEY_ID="${keys[0]}" AWS_SECRET_ACCESS_KEY="${keys[1]}" AWS_EC2_METADATA_DISABLED=true
if [[ "${1:-}" == scaling ]]; then
  shift
  exec python3 /app/ceph_scaling_experiment.py \
    --cephfs-root /mnt/cephfs --rados-id client.admin --rados-pool thesis-rados-lab \
    --s3-endpoint http://127.0.0.1:8080 --s3-region us-east-1 --output-dir /results "$@"
fi
exec python3 /app/ceph_crud_benchmark.py \
  --interfaces cephfs,rados,s3 --cephfs-root /mnt/cephfs \
  --rados-id client.admin --rados-pool thesis-rados-lab \
  --s3-endpoint http://127.0.0.1:8080 --s3-bucket benchmark --s3-region us-east-1 \
  --sizes 4K --objects 1000 --warmup-objects 1 --output-dir /results "$@"
