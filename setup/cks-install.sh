#!/usr/bin/env bash
# Install the additional tooling and shared configuration needed by the CKS lab.
# Run as root inside the VM (same convention as cka-install.sh). Idempotent.
set -Eeuo pipefail

export KUBECONFIG=/home/candidate/.kube/config
export DEBIAN_FRONTEND=noninteractive
say() { printf '\n\033[1;34m[cks-install]\033[0m %s\n' "$*"; }

[ "$(id -u)" = 0 ] || { echo "run as root"; exit 1; }
mkdir -p /opt/k8s-learning-lab/cks /opt/k8s-learning-lab/cks/base /opt/k8s-learning-lab/cks-backup /etc/kubernetes/audit/logs
chmod 755 /opt/k8s-learning-lab/cks

say "Base packages (etcdctl, AppArmor)"
if ! command -v etcdctl >/dev/null || ! command -v apparmor_parser >/dev/null; then
  apt-get update -qq
  apt-get install -y -qq etcd-client apparmor apparmor-utils
fi
getent group etcd >/dev/null || groupadd --system etcd
getent passwd etcd >/dev/null || useradd --system --gid etcd --home-dir /var/lib/etcd --shell /usr/sbin/nologin etcd

case "$(uname -m)" in
  x86_64|amd64) TRIVY_ARCH=64bit; KUBEBENCH_ARCH=amd64 ;;
  aarch64|arm64) TRIVY_ARCH=ARM64; KUBEBENCH_ARCH=arm64 ;;
  *) echo "Unsupported architecture: $(uname -m)" >&2; exit 1 ;;
esac

say "Trivy"
if ! command -v trivy >/dev/null; then
  curl -fsSL -o /tmp/trivy.tar.gz "https://github.com/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_Linux-${TRIVY_ARCH}.tar.gz"
  tar -xzf /tmp/trivy.tar.gz -C /usr/local/bin trivy
  chmod +x /usr/local/bin/trivy
fi

say "kube-bench"
if ! command -v kube-bench >/dev/null; then
  curl -fsSL -o /tmp/kube-bench.deb "https://github.com/aquasecurity/kube-bench/releases/download/v0.17.0/kube-bench_0.17.0_linux_${KUBEBENCH_ARCH}.deb"
  dpkg -i /tmp/kube-bench.deb >/tmp/kube-bench-install.log 2>&1 || apt-get -f install -y -qq
fi

say "gVisor runsc"
if ! command -v runsc >/dev/null; then
  curl -fsSL https://gvisor.dev/archive.key | gpg --dearmor -o /usr/share/keyrings/gvisor-archive-keyring.gpg 2>/dev/null || true
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/gvisor-archive-keyring.gpg] https://storage.googleapis.com/gvisor/releases release main" > /etc/apt/sources.list.d/gvisor.list
  apt-get update -qq
  apt-get install -y -qq runsc
fi

say "Falco"
if ! command -v falco >/dev/null; then
  curl -fsSL https://falco.org/repo/falcosecurity-packages.asc | gpg --dearmor -o /usr/share/keyrings/falco-archive-keyring.gpg 2>/dev/null || true
  echo "deb [signed-by=/usr/share/keyrings/falco-archive-keyring.gpg] https://download.falco.org/packages/deb stable main" > /etc/apt/sources.list.d/falcosecurity.list
  apt-get update -qq
  FALCO_FRONTEND=noninteractive FALCO_DRIVER_CHOICE=modern_ebpf FALCOCTL_ENABLED=no apt-get install -y -qq falco >/tmp/falco-install.log 2>&1
fi
# The exercise asks the learner to run Falco in the foreground with their own
# rules, so the packaged default daemon must not hold the eBPF probe.
systemctl disable --now falco.service >/dev/null 2>&1 || true

if ! docker image inspect nginx:1-alpine >/dev/null 2>&1; then
  docker pull nginx:1-alpine >/dev/null 2>&1 || true
fi

say "Copy CKS helper servers and install their units"
install -m 644 /lab/setup/cks/webhook-server.py /opt/k8s-learning-lab/cks/webhook-server.py
install -m 644 /lab/setup/cks/metadata-server.py /opt/k8s-learning-lab/cks/metadata-server.py
install -m 644 /lab/setup/cks/cks-webhook.service /etc/systemd/system/cks-webhook.service
install -m 644 /lab/setup/cks/cks-metadata.service /etc/systemd/system/cks-metadata.service
chmod 755 /opt/k8s-learning-lab/cks/webhook-server.py /opt/k8s-learning-lab/cks/metadata-server.py
systemctl daemon-reload
systemctl enable cks-webhook.service cks-metadata.service >/dev/null 2>&1 || true
systemctl restart cks-metadata.service

say "gVisor runtime in worker labs-worker-1"
W=labs-worker-1
if docker inspect "$W" >/dev/null 2>&1; then
  if ! docker exec "$W" test -x /usr/bin/runsc; then
    docker cp /usr/bin/runsc "$W":/usr/bin/runsc
    docker cp /usr/bin/containerd-shim-runsc-v1 "$W":/usr/bin/containerd-shim-runsc-v1
    docker cp /usr/bin/gvisor-bin "$W":/usr/bin/gvisor-bin
    docker exec "$W" mkdir -p /etc/containerd/conf.d
  fi
  if ! docker exec "$W" test -f /etc/containerd/conf.d/runsc.toml; then
    docker exec "$W" mkdir -p /etc/containerd/conf.d
    printf '%s\n' 'version = 4' '[plugins."io.containerd.cri.v1.runtime".containerd.runtimes.runsc]' '  runtime_type = "io.containerd.runsc.v1"' | docker exec -i "$W" tee /etc/containerd/conf.d/runsc.toml >/dev/null
    docker exec "$W" systemctl restart containerd
  fi
  if ! docker exec "$W" sh -c 'command -v apparmor_parser >/dev/null 2>&1'; then
    docker exec "$W" env DEBIAN_FRONTEND=noninteractive bash -c \
      'apt-get update -qq && apt-get install -y -qq apparmor apparmor-utils'
  fi
  # kubelet samples AppArmor availability at startup, so securityfs must be
  # mounted before kubelet. The shared worker boot unit now does this.
  if ! docker exec "$W" grep -q 'mount -t securityfs' /etc/systemd/system/container-mount-propagation.service 2>/dev/null; then
    docker cp /lab/setup/cka-node/container-mount-propagation.service "$W":/etc/systemd/system/container-mount-propagation.service
    docker exec "$W" systemctl daemon-reload
    docker exec "$W" systemctl restart containerd
    docker exec "$W" systemctl restart kubelet
  fi
  docker exec "$W" sh -c 'mountpoint -q /sys/kernel/security || mount -t securityfs securityfs /sys/kernel/security' || true
fi

say "Docker ICC enforcement shim for Docker 29's iptables-nft backend"
install -m 755 /lab/setup/cks/docker-icc-guard.sh /usr/local/sbin/ckad-docker-icc-guard.sh
install -d /etc/systemd/system/docker.service.d
install -m 644 /lab/setup/cks/docker-icc-guard.conf /etc/systemd/system/docker.service.d/10-ckad-icc-guard.conf
systemctl daemon-reload

say "CKS SSH aliases and hostnames"
python3 - <<'PY'
from pathlib import Path
hosts = Path('/etc/hosts')
line = '127.0.0.1 cks3477 cks8930 cks5608 cks7262 cks2546 cks4024 secure-ingress.test'
text = hosts.read_text()
if 'cks3477' not in text:
    hosts.write_text(text.rstrip() + '\n' + line + '\n')
ssh = Path('/home/candidate/.ssh/config')
text = ssh.read_text() if ssh.exists() else ''
if 'Host cks3477' not in text:
    text += (
        '\nHost cks3477 cks8930 cks5608 cks7262 cks2546 cks4024\n'
        '  HostName 127.0.0.1\n'
        '  User candidate\n'
        '  StrictHostKeyChecking no\n'
        '  UserKnownHostsFile /dev/null\n'
        '  LogLevel ERROR\n'
        '\nHost labs-worker-1\n'
        '  HostName 127.0.0.1\n'
        '  Port 2221\n'
        '  User candidate\n'
        '  StrictHostKeyChecking no\n'
        '  UserKnownHostsFile /dev/null\n'
        '  LogLevel ERROR\n'
    )
    ssh.write_text(text)
    ssh.chmod(0o600)
PY
chown candidate:candidate /home/candidate/.ssh/config 2>/dev/null || true

say "Calico + Cilium chaining"
if ! helm -n kube-system status cilium >/dev/null 2>&1; then
  kubectl apply -f /lab/manifests/cks/cilium-cni-configuration.yaml
  helm repo add cilium https://helm.cilium.io >/dev/null 2>&1 || true
  helm repo update >/dev/null
  helm -n kube-system upgrade --install cilium cilium/cilium --version 1.20.6 \
    --set cni.chainingMode=generic-veth --set cni.customConf=true \
    --set cni.configMap=cni-configuration --set routingMode=native \
    --set enableIPv4Masquerade=false --set enableIdentityMark=false --wait --timeout 10m
fi
kubectl -n kube-system rollout status ds/cilium --timeout=300s >/dev/null

say "Audit logging baseline"
if [ ! -f /opt/k8s-learning-lab/cks/base/kube-apiserver.yaml ]; then
  cp /etc/kubernetes/manifests/kube-apiserver.yaml /opt/k8s-learning-lab/cks-backup/pre-cks-kube-apiserver.yaml 2>/dev/null || true
  cp /etc/kubernetes/manifests/kube-controller-manager.yaml /opt/k8s-learning-lab/cks/base/kube-controller-manager.yaml
  cat > /etc/kubernetes/audit/policy.yaml <<'EOPOL'
apiVersion: audit.k8s.io/v1
kind: Policy
rules:
- level: Metadata
EOPOL
  touch /etc/kubernetes/audit/logs/audit.log
  python3 - <<'PY'
import yaml, os
p='/etc/kubernetes/manifests/kube-apiserver.yaml'
d=yaml.safe_load(open(p)); c=d['spec']['containers'][0]; cmd=c['command']
for kv in ['--audit-policy-file=/etc/kubernetes/audit/policy.yaml','--audit-log-path=/etc/kubernetes/audit/logs/audit.log','--audit-log-maxsize=5','--audit-log-maxbackup=10']:
    name=kv.split('=',1)[0]
    cmd[:]=[x for x in cmd if not (x==name or x.startswith(name+'='))]
    cmd.append(kv)
vols=d['spec'].setdefault('volumes',[])
if not any(v.get('name')=='audit' for v in vols):
    vols.append({'name':'audit','hostPath':{'path':'/etc/kubernetes/audit','type':'DirectoryOrCreate'}})
mounts=c.setdefault('volumeMounts',[])
if not any(m.get('name')=='audit' for m in mounts):
    mounts.append({'name':'audit','mountPath':'/etc/kubernetes/audit'})
tmp=p+'.tmp'
mode=os.stat(p).st_mode & 0o7777
with open(tmp,'w') as fh:
    yaml.safe_dump(d,fh,sort_keys=False)
os.chmod(tmp,mode)
os.replace(tmp,p)  # same directory: /tmp is tmpfs in the cloud image (EXDEV otherwise)
PY
  cp /etc/kubernetes/audit/policy.yaml /opt/k8s-learning-lab/cks/base/audit-policy.yaml
  cp /etc/kubernetes/manifests/kube-apiserver.yaml /opt/k8s-learning-lab/cks/base/kube-apiserver.yaml
  for i in $(seq 1 60); do kubectl get --raw=/readyz >/dev/null 2>&1 && break; sleep 2; done
fi


say "Preloaded go-trivy-scanner image and vulnerability cache (CKS B admission exercise)"
SCANNER_IMAGE="calvarado2004/trivy-scan-k8s@sha256:c26d2e238ec4d84b91b09e5e6098373e47db66a5e89e49c0ce0d00a4e35bc27c"
SCANNER_CACHE=/opt/k8s-learning-lab/cksb/scanner-cache
SCANNER_IMAGES="nginx:1.14.2 busybox:1.36 nginx:1.30.9"
mkdir -p /opt/k8s-learning-lab/cksb "$SCANNER_CACHE"
chmod 0777 "$SCANNER_CACHE"
# The published scanner image is amd64-only. On arm64 hosts (Apple silicon)
# register qemu binfmt so Docker can run the real image instead of a mock.
if [ "$(uname -m)" = "aarch64" ] && ! ls /proc/sys/fs/binfmt_misc/qemu-x86_64 >/dev/null 2>&1; then
  apt-get update -qq
  apt-get install -y -qq qemu-user-static binfmt-support
  systemctl restart systemd-binfmt >/dev/null 2>&1 || true
fi
if ! docker image inspect "$SCANNER_IMAGE" >/dev/null 2>&1; then
  docker pull --platform linux/amd64 "$SCANNER_IMAGE" >/dev/null
fi
# The image is baked in above. Warm Trivy's vulnerability DB and the layers of
# the images used by the exercise once, in the golden image, so that the
# candidate's scans are fast and do not depend on the Internet.
if [ "$(cat "$SCANNER_CACHE/.warmed" 2>/dev/null || true)" != "$SCANNER_IMAGE" ]; then
  docker rm -f cksb-trivy-warm >/dev/null 2>&1 || true
  docker run -d --name cksb-trivy-warm --platform linux/amd64 \
    -p 127.0.0.1:18081:8080 -v "$SCANNER_CACHE":/tmp/.cache "$SCANNER_IMAGE" >/dev/null
  for _ in $(seq 1 60); do
    curl -sf --max-time 2 http://127.0.0.1:18081/healthz >/dev/null && break
    sleep 2
  done
  for image in $SCANNER_IMAGES; do
    curl -s --max-time 600 -X POST http://127.0.0.1:18081/scan \
      -H 'Content-Type: application/json' \
      -d "{\"apiVersion\":\"imagepolicy.k8s.io/v1alpha1\",\"kind\":\"ImageReview\",\"spec\":{\"containers\":[{\"image\":\"$image\"}],\"namespace\":\"default\"}}" >/dev/null
  done
  docker rm -f cksb-trivy-warm >/dev/null 2>&1 || true
  echo "$SCANNER_IMAGE" > "$SCANNER_CACHE/.warmed"
  chmod 0644 "$SCANNER_CACHE/.warmed"
fi
# systemd-binfmt can run before the qemu registration is usable on some
# arm64 boots. Register it again before Docker starts the amd64 scanner.
cat > /usr/local/sbin/cksb-binfmt-guard.sh <<'EOF'
#!/bin/sh
if [ "$(uname -m)" = "aarch64" ] && [ ! -e /proc/sys/fs/binfmt_misc/qemu-x86_64 ]; then
  systemctl restart systemd-binfmt.service >/dev/null 2>&1 || true
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    [ -e /proc/sys/fs/binfmt_misc/qemu-x86_64 ] && break
    sleep 1
  done
fi
EOF
chmod 0755 /usr/local/sbin/cksb-binfmt-guard.sh
cat > /etc/systemd/system/cksb-trivy-scanner.service <<EOF
[Unit]
Description=go-trivy-scanner image-policy admission backend (preloaded image)
After=docker.service
Requires=docker.service

[Service]
Restart=always
RestartSec=5
ExecStartPre=-/usr/bin/docker rm -f cksb-trivy-scanner
ExecStartPre=/usr/local/sbin/cksb-binfmt-guard.sh
ExecStart=/usr/bin/docker run --rm --name cksb-trivy-scanner --platform linux/amd64 -p 127.0.0.1:18080:8080 -e TRIVY_SKIP_DB_UPDATE=true -v $SCANNER_CACHE:/tmp/.cache $SCANNER_IMAGE
ExecStop=/usr/bin/docker rm -f cksb-trivy-scanner

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable cksb-trivy-scanner.service >/dev/null 2>&1 || true
systemctl restart cksb-trivy-scanner.service
for _ in $(seq 1 60); do
  curl -sf --max-time 2 http://127.0.0.1:18080/healthz >/dev/null && break
  sleep 2
done
# The CKS B kubelet exercise changes this file; keep a secure baseline so a
# lab switch always restores it.
if [ -f /var/lib/kubelet/config.yaml ] && [ ! -f /opt/k8s-learning-lab/cksb/kubelet-worker-1-config.yaml ] && docker inspect labs-worker-1 >/dev/null 2>&1; then
  docker exec labs-worker-1 cat /var/lib/kubelet/config.yaml > /opt/k8s-learning-lab/cksb/kubelet-worker-1-config.yaml
  chmod 0600 /opt/k8s-learning-lab/cksb/kubelet-worker-1-config.yaml
fi

say "CKS install complete"
for b in etcdctl trivy kube-bench runsc falco apparmor_parser; do printf '  %-14s %s\n' "$b" "$(command -v $b)"; done
