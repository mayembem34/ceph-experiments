# Disposable Docker benchmark clients

This image packages the existing benchmark and its CephFS, librados, and S3 dependencies. It connects to your existing Ceph cluster. Containers can be created for each run and removed afterward; CSV and JSON results remain in a host directory. It does not deploy Ceph daemons or create/delete pools, buckets, or the cluster.

## Build once

Use Docker Engine with Docker Compose v2 on the Linux host that can reach your Ceph monitors, OSDs, and RGW. For CephFS, mount the filesystem on that host before starting the container.

From the repository root:

```bash
cp .env.example .env
mkdir -p ceph-benchmark-results
docker build -t ceph-benchmark:local .
docker run --rm ceph-benchmark:local --help
```

Edit `.env` for your paths, pool, bucket, endpoint, and restricted test credentials. Set `LOCAL_UID` and `LOCAL_GID` to the values printed by `id -u` and `id -g`. The results directory, CephFS test directory, and Ceph config/keyring must be accessible to that identity. Do not make a keyring world-readable; use a dedicated readable configuration directory for the restricted benchmark identity. If the config contains absolute keyring paths, those paths must resolve inside `/etc/ceph` in the container.

The image uses Ubuntu 24.04 distribution packages, including the matching system Python and compiled `rados` binding. It does not pin the client to the lab server's exact Ceph 19.2.3 version. Record the image ID and client package versions alongside Docker experiments:

```bash
docker image inspect ceph-benchmark:local --format '{{.Id}}'
docker run --rm --entrypoint dpkg-query ceph-benchmark:local -W python3 python3-rados ceph-common python3-boto3
```

## Run and automatically remove the container

Each command uses the existing image without rebuilding. Run interfaces sequentially to avoid competing benchmark workloads:

```bash
docker compose run --rm --no-deps cephfs
docker compose run --rm --no-deps rados
docker compose run --rm --no-deps s3
```

Defaults are 4 KiB objects, a 1 KiB partial update, 1,000 objects, and one warm-up object. Change the workload in `.env`, or override variables for one run:

```bash
BENCHMARK_OBJECTS=5 docker compose run --rm --no-deps s3
```

CephFS uses the existing host mount at `CEPHFS_HOST_PATH`; the benchmark checks that its filesystem type is `ceph` and refuses local filesystems. It needs no privileged container or mount capability. Mount CephFS before starting each container; an unmount/remount requires creating a new container. RADOS mounts `CEPH_CONFIG_DIR` read-only. S3 receives credentials through runtime environment variables, which Docker administrators can inspect. The image build context excludes credentials and results.

The services use Linux host networking to reach the addresses advertised by the lab cluster. They run as the configured user with a read-only container filesystem and dropped capabilities. No host PID namespace or Docker socket is exposed.

## Stop, remove, and reuse

For a named background run:

```bash
docker compose run -d --name ceph-bench-s3 --no-deps s3
docker logs -f ceph-bench-s3
docker stop ceph-bench-s3
docker rm ceph-bench-s3
```

Stopping an active run may leave benchmark objects; use its printed run ID for scoped cleanup as described in the benchmark README. Finished CSV/JSON files in `ceph-benchmark-results/` survive container deletion. Output is written at run completion, so an interrupted run may not have a final report.

To remove stopped Compose containers and then the reusable image:

```bash
docker compose down
docker image rm ceph-benchmark:local
```

Removing a client container or image does not destroy Ceph data or the cluster. Rebuild the image when the benchmark changes.

## Export an image and load it elsewhere

```bash
docker save ceph-benchmark:local | gzip > ceph-benchmark.tar.gz
# On another Linux machine with the same CPU architecture:
docker load -i ceph-benchmark.tar.gz
```

Copy the repository's Compose file and `.env.example` to that machine, prepare its mounts and local `.env`, and use the same run commands. The saved image contains dependencies, so loading/running it does not require downloading Python packages. Access to the Ceph cluster is still required. Build separately on ARM64 if needed; the GitHub workflow exports Linux AMD64.

The **Build benchmark Docker image** GitHub Actions workflow runs on relevant pushes to `main` and can also be started manually. After a successful run, download its `ceph-benchmark-linux-amd64` artifact, unzip it, and load `ceph-benchmark-linux-amd64.tar.gz` with `docker load -i`. Artifacts expire after seven days; keep a downloaded copy for longer reuse. The workflow checks Compose, builds the image, opens CLI help, and imports both client libraries. It cannot verify live cluster access without your lab connection and credentials.

## Interpreting Docker resource measurements

Record these as separate Docker runs. The benchmark reads `/proc`: system CPU, load, and available memory may describe the Docker host rather than the container's cgroup limits. Process RSS describes the benchmark process, excluding the Docker daemon, kernel CephFS client/cache, and remote Ceph daemons. Containerization does not turn these measurements into total cluster usage. Compare native and Docker runs with the same workload, cache conditions, client versions, and background load.

References: [Docker bind mounts](https://docs.docker.com/engine/storage/bind-mounts/), [host networking](https://docs.docker.com/engine/network/drivers/host/), [Compose disposable runs](https://docs.docker.com/reference/cli/docker/compose/run/).

## Create and destroy a separate Ceph lab

The second image, `ceph-benchmark-lab:local`, starts a fresh, isolated cluster with one monitor, manager, OSD, MDS, RGW, and a CephFS FUSE mount. It creates its own configuration, random credentials, pools, and S3 bucket inside the container. It uses no existing `/etc/ceph` configuration, host CephFS mount, raw disks, or host network. Nothing is published to the host network.

This lab uses Ubuntu's packaged Ceph version, a single replica, and an 8 GiB sparse BlueStore backing file in the container's writable layer. Allow at least 8 GiB free disk space and several GiB of RAM. It is for functional experiments; its FUSE client, single OSD, and shared container resources make its performance different from the existing distributed Squid lab. The benchmark runs inside the lab container so all advertised loopback addresses resolve correctly.

On Linux, ensure `/dev/fuse` exists (`sudo modprobe fuse` if needed). The lab grants `SYS_ADMIN`, access to `/dev/fuse`, and disables its AppArmor profile for the FUSE mount. Use this isolated development environment only with trusted code. It does not use a privileged container or expose raw host disks.

```bash
mkdir -p ceph-benchmark-results
docker compose -f compose.lab.yaml build
docker compose -f compose.lab.yaml up -d --wait --wait-timeout 240
# Inspect the new lab:
docker compose -f compose.lab.yaml exec lab ceph -s
# Quick functional run across all three interfaces:
docker compose -f compose.lab.yaml exec lab bash /app/lab-benchmark.sh --objects 5
# Full 1,000-object run:
docker compose -f compose.lab.yaml exec lab bash /app/lab-benchmark.sh
```

First startup bootstraps the cluster and can take several minutes; later runs reuse that running lab immediately. Inspect startup failures with `docker compose -f compose.lab.yaml logs lab`. Single-replica health warnings are expected for this lab. Reports are written by root in the host results directory; on Linux you can restore ownership with `sudo chown -R "$(id -u):$(id -g)" ceph-benchmark-results`.

Destroy this disposable lab, including its configuration, credentials, and all stored objects:

```bash
docker compose -f compose.lab.yaml down
```

Only the host results directory and built images remain. `up -d --wait` creates a completely new cluster after `down`. This container intentionally does not support restarting an old cluster: use `down` and `up` to reset. To remove the lab image as well:

```bash
docker image rm ceph-benchmark-lab:local
```

Export the lab image for reuse without rebuilding dependencies:

```bash
docker save ceph-benchmark-lab:local | gzip > ceph-benchmark-lab.tar.gz
docker load -i ceph-benchmark-lab.tar.gz
```

An image contains the installed software and startup scripts. The running cluster's generated state belongs to the container and is deliberately excluded from the reusable image. See [Ceph manual deployment](https://docs.ceph.com/en/reef/install/manual-deployment/) for the bootstrap commands.
