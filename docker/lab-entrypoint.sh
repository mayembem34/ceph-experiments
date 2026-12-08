#!/usr/bin/env bash
set -Eeuo pipefail
pids=()
shutdown() {
  trap - EXIT INT TERM
  [[ ! -f /run/rgw.log ]] || tail -n 100 /run/rgw.log
  rm -f /run/lab-ready
  fusermount -u /mnt/cephfs 2>/dev/null || true
  if ((${#pids[@]})); then
    kill "${pids[@]}" 2>/dev/null || true
    wait "${pids[@]}" 2>/dev/null || true
  fi
}
trap shutdown EXIT INT TERM
start() { "$@" & pids+=("$!"); }
retry() {
  local attempt
  for attempt in {1..120}; do
    if "$@"; then return 0; fi
    for daemon_pid in "${pids[@]}"; do
      kill -0 "$daemon_pid" 2>/dev/null || { echo "Ceph daemon exited during bootstrap: $daemon_pid" >&2; return 1; }
    done
    sleep 1
  done
  echo "Timed out waiting for: $*" >&2
  return 1
}
if [[ -f /etc/ceph/ceph.conf ]]; then
  echo 'This lab is disposable: use compose down, then up to create a fresh cluster.' >&2
  exit 1
fi
mkdir -p /etc/ceph /var/run/ceph /var/lib/ceph/{mon/ceph-a,mgr/ceph-a,mds/ceph-a,osd/ceph-0} /mnt/cephfs
fsid=$(uuidgen)
cat > /etc/ceph/ceph.conf <<CONF
[global]
fsid = $fsid
mon host = 127.0.0.1
mon initial members = a
public addr = 127.0.0.1
cluster addr = 127.0.0.1
setuser = root
setgroup = root
osd pool default size = 1
osd pool default min size = 1
osd pool default pg num = 8
mon allow pool size one = true
mon max pg per osd = 1000
osd memory target = 1073741824
bluestore block size = 8589934592
bluestore block create = true
bluestore block db create = false
bluestore block wal create = false
ms bind ipv6 = false
log to stderr = true
err to stderr = true
log file =
[client.rgw.a]
rgw frontends = beast port=8080
rgw thread pool size = 16
rgw max concurrent requests = 64
rgw data = /var/lib/ceph/radosgw/ceph-rgw.a
CONF
ceph-authtool --create-keyring /tmp/mon.keyring --gen-key -n mon. --cap mon 'allow *'
ceph-authtool --create-keyring /etc/ceph/ceph.client.admin.keyring --gen-key -n client.admin --cap mon 'allow *' --cap osd 'allow *' --cap mgr 'allow *' --cap mds 'allow *'
ceph-authtool /tmp/mon.keyring --import-keyring /etc/ceph/ceph.client.admin.keyring
monmaptool --create --add a 127.0.0.1 --fsid "$fsid" /tmp/monmap
ceph-mon --mkfs -i a --monmap /tmp/monmap --keyring /tmp/mon.keyring
start ceph-mon -f -i a
retry timeout 5 ceph -s
ceph auth get-or-create mgr.a mon 'allow profile mgr' osd 'allow *' mds 'allow *' -o /var/lib/ceph/mgr/ceph-a/keyring
start ceph-mgr -f -i a
osd_uuid=$(uuidgen)
osd_secret=$(ceph-authtool --gen-print-key)
printf '{"cephx_secret":"%s"}' "$osd_secret" > /tmp/osd-secret.json
ceph osd new "$osd_uuid" 0 -i /tmp/osd-secret.json
ceph-authtool --create-keyring /var/lib/ceph/osd/ceph-0/keyring -n osd.0 --add-key "$osd_secret"
rm /tmp/osd-secret.json
unset osd_secret
ceph-osd -i 0 --mkfs --osd-uuid "$osd_uuid"
ceph osd crush add osd.0 1.0 host=lab
start ceph-osd -f -i 0
retry bash -c 'ceph osd dump -f json | python3 -c '\''import json,sys; assert json.load(sys.stdin)["osds"][0]["up"] == 1'\'''
ceph osd pool create thesis-rados-lab 8
ceph osd pool application enable thesis-rados-lab rados
ceph osd pool create cephfs_data 8
ceph osd pool create cephfs_metadata 8
ceph fs new cephfs cephfs_metadata cephfs_data
ceph fs set cephfs standby_count_wanted 0
ceph auth get-or-create mds.a mon 'allow profile mds' osd 'allow *' mds 'allow' -o /var/lib/ceph/mds/ceph-a/keyring
start ceph-mds -f -i a
retry ceph-fuse --id admin /mnt/cephfs
mkdir -p /var/lib/ceph/radosgw/ceph-rgw.a
ceph auth get-or-create client.rgw.a mon 'allow rw' osd 'allow rwx' -o /etc/ceph/ceph.client.rgw.a.keyring
start radosgw -f -n client.rgw.a --keyring /etc/ceph/ceph.client.rgw.a.keyring > /run/rgw.log 2>&1
radosgw-admin user create --uid=benchmark --display-name='Disposable benchmark' > /run/lab-s3.json
retry python3 -c 'import socket; socket.create_connection(("127.0.0.1", 8080), timeout=2).close()'
python3 - <<'PY'
import json, boto3
key = json.load(open('/run/lab-s3.json'))['keys'][0]
s3 = boto3.client('s3', endpoint_url='http://127.0.0.1:8080', aws_access_key_id=key['access_key'], aws_secret_access_key=key['secret_key'], region_name='us-east-1')
s3.create_bucket(Bucket='benchmark')
PY
chmod 600 /run/lab-s3.json
touch /run/lab-ready
echo 'Disposable lab ready. Run bash /app/lab-benchmark.sh inside this container.'
# Exit if any managed foreground Ceph daemon exits.
wait -n "${pids[@]}"
