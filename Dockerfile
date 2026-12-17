FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Use the distribution Python so the compiled librados binding matches Python.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates ceph-common python3 python3-rados python3-boto3 util-linux \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /results /mnt/cephfs \
    && chown 1000:1000 /results

WORKDIR /app
COPY benchmarks/ceph_crud_benchmark.py /app/ceph_crud_benchmark.py
COPY benchmarks/ceph_scaling_experiment.py /app/ceph_scaling_experiment.py
USER 1000:1000
ENTRYPOINT ["python3", "/app/ceph_crud_benchmark.py"]
CMD ["--help"]
