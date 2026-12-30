#!/usr/bin/env bash
# Reference answer: CKA 03 — Save an etcd snapshot
set -Eeuo pipefail

sudo mkdir -p /course/cka/03 && sudo chmod 777 /course/cka/03
sudo ETCDCTL_API=3 etcdctl --endpoints=https://127.0.0.1:2379 --cacert=/etc/kubernetes/pki/etcd/ca.crt --cert=/etc/kubernetes/pki/etcd/server.crt --key=/etc/kubernetes/pki/etcd/server.key snapshot save /course/cka/03/etcd-backup.db
sudo chmod 644 /course/cka/03/etcd-backup.db
ETCDCTL_API=3 etcdctl snapshot status /course/cka/03/etcd-backup.db
