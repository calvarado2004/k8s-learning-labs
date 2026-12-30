#!/usr/bin/env bash
# One-time host-side provisioning for the CKAD Lima VM.
# Run with:  limactl shell k8s-learning-lab -- sudo bash /lab/setup/provision.sh
set -Eeuo pipefail

LAB_DIR=/opt/k8s-learning-lab
K8S_VERSION=v1.37.4
export DEBIAN_FRONTEND=noninteractive
mkdir -p "$LAB_DIR"
exec > >(tee -a /var/log/k8s-learning-lab-provision.log) 2>&1

log() { printf '\n\033[1;34m[k8s-learning-lab]\033[0m %s\n' "$*"; }

if [[ ${EUID} -ne 0 ]]; then
  echo "Run provision.sh as root" >&2
  exit 1
fi

log "Installing base tools"
apt-get update
apt-get install -y --no-install-recommends \
  ca-certificates curl gnupg lsb-release jq git vim nano bash-completion \
  rsync python3-yaml net-tools ethtool socat conntrack iproute2 iptables \
  openssh-client openssh-server cron logrotate apt-transport-https

# ---------------------------------------------------------------- host identity
log "Configuring hostname and internal SSH aliases"
hostnamectl set-hostname labs-control
if grep -q 'lima-k8s-learning-lab' /etc/hosts; then
  sed -i 's/lima-k8s-learning-lab/labs-control/g' /etc/hosts
fi
if ! grep -q 'ckad7326' /etc/hosts; then
  printf '\n127.0.0.1 labs-control ckad7326 ckad9043 titan.galaxy.mine registry.labs.local\n' >> /etc/hosts
fi

install -d -o candidate -g candidate -m 700 /home/candidate/.ssh
if [[ ! -f /home/candidate/.ssh/id_ed25519 ]]; then
  sudo -u candidate ssh-keygen -q -t ed25519 -N '' -f /home/candidate/.ssh/id_ed25519
fi
# Preserve the host Lima key installed by cloud-init: the web terminal's SSH
# PTY uses it. Only append the candidate's own key when it is not already
# present; do not replace authorized_keys.
touch /home/candidate/.ssh/authorized_keys
if ! grep -qxF "$(cat /home/candidate/.ssh/id_ed25519.pub)" /home/candidate/.ssh/authorized_keys; then
  cat /home/candidate/.ssh/id_ed25519.pub >> /home/candidate/.ssh/authorized_keys
fi
chown candidate:candidate /home/candidate/.ssh/authorized_keys
chmod 600 /home/candidate/.ssh/authorized_keys
cat > /home/candidate/.ssh/config <<'EOF'
Host labs-control ckad7326 ckad9043 titan.galaxy.mine
  User candidate
  StrictHostKeyChecking accept-new
  LogLevel ERROR
EOF
chown candidate:candidate /home/candidate/.ssh/config
chmod 600 /home/candidate/.ssh/config
systemctl enable --now ssh

# --------------------------------------------------------------------- sysctls
log "Loading kernel modules and sysctls for Kubernetes"
cat > /etc/modules-load.d/k8s-learning-lab.conf <<'EOF'
overlay
br_netfilter
EOF
modprobe overlay
modprobe br_netfilter
cat > /etc/sysctl.d/99-k8s-learning-lab.conf <<'EOF'
net.bridge.bridge-nf-call-iptables = 1
net.bridge.bridge-nf-call-ip6tables = 1
net.ipv4.ip_forward = 1
fs.inotify.max_user_instances = 4096
fs.inotify.max_user_watches = 1048576
EOF
sysctl --system >/dev/null
swapoff -a || true
sed -ri '/\sswap\s/s/^([^#])/#\1/' /etc/fstab || true

# ----------------------------------------------------------------------- docker
log "Installing Docker Engine and containerd"
install -m 0755 -d /etc/apt/keyrings
if [[ ! -s /etc/apt/keyrings/docker.gpg ]]; then
  curl -fsSL --retry 8 --retry-delay 5 --retry-all-errors --connect-timeout 20 https://download.docker.com/linux/ubuntu/gpg \
    | gpg --dearmor --yes -o /etc/apt/keyrings/docker.gpg
  chmod a+r /etc/apt/keyrings/docker.gpg
fi
. /etc/os-release
if [[ ! -f /etc/apt/sources.list.d/docker.list ]]; then
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" \
    > /etc/apt/sources.list.d/docker.list
fi

log "Adding the Kubernetes v1.37 package repository"
if [[ ! -s /etc/apt/keyrings/kubernetes-apt-keyring.gpg ]]; then
  curl -fsSL --retry 8 --retry-delay 5 --retry-all-errors --connect-timeout 20 https://pkgs.k8s.io/core:/stable:/v1.37/deb/Release.key \
    | gpg --dearmor --yes -o /etc/apt/keyrings/kubernetes-apt-keyring.gpg
  chmod a+r /etc/apt/keyrings/kubernetes-apt-keyring.gpg
fi
if [[ ! -f /etc/apt/sources.list.d/kubernetes.list ]]; then
  echo "deb [signed-by=/etc/apt/keyrings/kubernetes-apt-keyring.gpg] https://pkgs.k8s.io/core:/stable:/v1.37/deb/ /" \
    > /etc/apt/sources.list.d/kubernetes.list
fi

apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin
apt-get install -y kubelet kubeadm kubectl
apt-mark hold kubelet kubeadm kubectl
log "Versions: $(kubeadm version -o short), $(kubectl version --client=true -o yaml 2>/dev/null | awk '/gitVersion:/{print $2; exit}')"

# -------------------------------------------------------- container runtime cfg
log "Configuring containerd for the systemd cgroup driver"
mkdir -p /etc/containerd
containerd config default > /etc/containerd/config.toml
sed -i 's/SystemdCgroup = false/SystemdCgroup = true/g' /etc/containerd/config.toml
PAUSE_IMAGE=$(kubeadm config images list --kubernetes-version "$K8S_VERSION" 2>/dev/null | grep '/pause:' | head -1)
if [[ -n "$PAUSE_IMAGE" ]]; then
  PAUSE_IMAGE="$PAUSE_IMAGE" python3 - <<'PY'
import os, re
from pathlib import Path
p = Path('/etc/containerd/config.toml')
s = p.read_text()
# containerd 1.x calls this sandbox_image; containerd 2.x uses sandbox under
# the CRI image plugin. Match both without touching unrelated "sandboxer" keys.
s, n = re.subn(r'(?m)^(\s*sandbox(?:_image)?\s*=\s*).*$', r'\1"' + os.environ['PAUSE_IMAGE'] + '"', s)
if n == 0:
    print('warning: sandbox image line not found in containerd config')
p.write_text(s)
PY
fi
grep -q 'SystemdCgroup = true' /etc/containerd/config.toml

install -d /etc/docker
# Match Docker's bridge MTU to the primary interface.  On KubeVirt the VM NIC
# sits on the cluster pod network (1400 on OVN-Kubernetes, 1500 on Lima); with
# Docker's 1500 default, large TLS handshakes stall inside containers.
PRIMARY_IF=$(ip route get 1.1.1.1 2>/dev/null | sed -n 's/.* dev \([^ ]*\).*/\1/p' | head -1)
NODE_MTU=$(cat "/sys/class/net/${PRIMARY_IF:-eth0}/mtu" 2>/dev/null || echo 1500)
NODE_MTU="${NODE_MTU:-1500}"
log "Docker bridge MTU: $NODE_MTU (primary interface ${PRIMARY_IF:-unknown})"
cat > /etc/docker/daemon.json <<EOF
{
  "mtu": ${NODE_MTU},
  "exec-opts": ["native.cgroupdriver=systemd"],
  "insecure-registries": ["registry.labs.local:5000"],
  "registry-mirrors": ["https://mirror.gcr.io"],
  "log-driver": "json-file",
  "log-opts": {"max-size": "10m", "max-file": "2"}
}
EOF
systemctl daemon-reload
systemctl enable --now containerd docker
systemctl restart containerd docker
bash /lab/setup/containerd-insecure-registry.sh
systemctl enable kubelet

# --------------------------------------------------------------- kubeadm init
if [[ ! -f /etc/kubernetes/admin.conf ]]; then
  log "Initialising the Kubernetes control plane ($K8S_VERSION)"
  NODE_IP=$(ip -4 -o addr show scope global | awk '{print $4}' | cut -d/ -f1 | head -1)
  log "Node IP: $NODE_IP"
  kubeadm config images pull --kubernetes-version "$K8S_VERSION" \
    --cri-socket unix:///run/containerd/containerd.sock
  kubeadm init \
    --kubernetes-version "$K8S_VERSION" \
    --pod-network-cidr 10.244.0.0/16 \
    --apiserver-advertise-address "$NODE_IP" \
    --cri-socket unix:///run/containerd/containerd.sock
else
  log "A control plane already exists; reusing it"
fi

export KUBECONFIG=/etc/kubernetes/admin.conf
install -d -o candidate -g candidate -m 700 /home/candidate/.kube
install -o candidate -g candidate -m 600 /etc/kubernetes/admin.conf /home/candidate/.kube/config
install -d -m 700 /root/.kube
install -m 600 /etc/kubernetes/admin.conf /root/.kube/config
if ! grep -q 'K8S_LAB_BASHRC' /home/candidate/.bashrc 2>/dev/null; then
  cat >> /home/candidate/.bashrc <<'EOF'

# K8S_LAB_BASHRC
export KUBECONFIG=/home/candidate/.kube/config
alias k=kubectl
source <(kubectl completion bash)
complete -o default -F __start_kubectl k
cd ~ 2>/dev/null || true
EOF
fi
chown candidate:candidate /home/candidate/.bashrc

# ------------------------------------------------------------------- manifests
log "Copying lab manifests to /opt/k8s-learning-lab"
rm -rf "$LAB_DIR/manifests"
cp -a /lab/manifests "$LAB_DIR/manifests"

# ------------------------------------------------------------------ networking
log "Installing Calico CNI v3.33.1 (VXLAN; NetworkPolicy-capable)"
kubectl apply -f "$LAB_DIR/manifests/upstream/calico-k8s.yaml"
if ! kubectl wait --for=condition=Ready node/labs-control --timeout=300s; then
  echo "Node did not become Ready; recent pods:" >&2
  kubectl -n kube-system get pods -o wide >&2 || true
  exit 1
fi
kubectl -n kube-system rollout status ds/calico-node --timeout=300s
kubectl -n kube-system rollout status deployment/calico-kube-controllers --timeout=300s
# CoreDNS was created before the CNI existed, so restart it onto Calico.
kubectl -n kube-system rollout restart deployment/coredns
kubectl -n kube-system rollout status deployment/coredns --timeout=240s

log "Installing ingress-nginx v1.15.1 and exposing HTTP on NodePort 30080"
kubectl apply -f "$LAB_DIR/manifests/upstream/ingress-nginx-deploy.yaml"
# No worker node exists yet at first boot. The ingress-nginx manifest has no
# control-plane toleration, so temporarily lift the taint to let its controller
# schedule. cka-install.sh restores it through cka-nodes.sh ensure after the
# worker containers are ready.
kubectl taint nodes labs-control node-role.kubernetes.io/control-plane:NoSchedule- >/dev/null 2>&1 || true
kubectl -n ingress-nginx rollout status deployment/ingress-nginx-controller --timeout=300s
kubectl -n ingress-nginx patch service ingress-nginx-controller --type=json \
  -p '[{"op":"add","path":"/spec/ports/0/nodePort","value":30080}]'
kubectl -n ingress-nginx wait --for=condition=Ready pod \
  -l app.kubernetes.io/component=controller --timeout=300s
# A 404 from an empty controller is the expected healthy response.
for i in $(seq 1 30); do
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 3 http://titan.galaxy.mine:30080/ || true)
  if [[ "$code" == "404" ]]; then break; fi
  sleep 2
done
log "Ingress empty-controller probe: HTTP $code (404 expected)"

# ---------------------------------------------------------------- Docker registry
log "Starting the local Docker registry"
if [[ "$(docker inspect -f '{{.State.Running}}' registry 2>/dev/null || true)" != "true" ]]; then
  docker rm -f registry >/dev/null 2>&1 || true
  if ! docker image inspect registry:2 >/dev/null 2>&1; then
    # Anonymous Docker Hub pulls can return HTTP 429 on a fresh machine.
    # The daemon mirror normally handles this; fall back to an explicit mirror
    # and normalize the local tag expected by the rest of the lab.
    docker pull registry:2 || docker pull mirror.gcr.io/library/registry:2
    docker tag mirror.gcr.io/library/registry:2 registry:2 >/dev/null 2>&1 || true
  fi
  docker run -d --restart=always --name registry -p 5000:5000 registry:2
fi
for i in $(seq 1 60); do
  if curl -fsS --max-time 2 http://registry.labs.local:5000/v2/ >/dev/null 2>&1; then break; fi
  sleep 1
done
curl -fsS http://registry.labs.local:5000/v2/

# ------------------------------------------------------------ candidate ergonomics
if ! grep -q 'ssh ckad' /home/candidate/.bashrc 2>/dev/null; then
  cat >> /home/candidate/.bashrc <<'EOF'

# Local CKAD instance aliases used by the scenario text
alias labs-control='ssh labs-control'
EOF
fi
chown candidate:candidate /home/candidate/.bashrc
# Keep the aliases working in a fresh login shell too.
grep -qx 'export KUBECONFIG=/home/candidate/.kube/config' /home/candidate/.profile 2>/dev/null || \
  echo 'export KUBECONFIG=/home/candidate/.kube/config' >> /home/candidate/.profile
chown candidate:candidate /home/candidate/.profile

log "Installing the shared CKA prerequisites (Helm, metrics-server, Gateway API, workers)"
bash /lab/setup/cka-install.sh
log "Installing the CKS prerequisites (Cilium chaining, Trivy, kube-bench, gVisor, Falco, audit baseline)"
bash /lab/setup/cks-install.sh
bash /lab/setup/coredns-learning.sh
log "Seeding the first original CKAD 17 exercises"
bash /lab/setup/seed-lab.sh --reset

log "Installing the real XFCE desktop (TigerVNC + noVNC, Notes, desktop icons)"
bash /lab/setup/xfce-install.sh

log "Provisioning complete"
touch "$LAB_DIR/provisioned"
printf 'Kubernetes: '; kubectl version -o json | jq -r '.serverVersion.gitVersion'
kubectl get nodes -o wide
