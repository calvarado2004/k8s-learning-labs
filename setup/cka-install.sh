#!/usr/bin/env bash
# Shared infrastructure needed by the CKA lab (and harmless for CKAD).
# Idempotent; run with sudo inside the VM: sudo bash /lab/setup/cka-install.sh
set -Eeuo pipefail

export KUBECONFIG=/etc/kubernetes/admin.conf
HELM_VERSION=v3.22.2
NGINX_GATEWAY_VERSION=2.9.2
LAB_DIR=/opt/k8s-learning-lab
log() { printf '\n\033[1;33m[cka-install]\033[0m %s\n' "$*"; }

if [[ ${EUID} -ne 0 ]]; then echo "Run as root" >&2; exit 1; fi
mkdir -p "$LAB_DIR/prewarm" "$LAB_DIR/charts" "$LAB_DIR/tmp"

case "$(uname -m)" in
  x86_64|amd64) HELM_ARCH=amd64 ;;
  aarch64|arm64) HELM_ARCH=arm64 ;;
  *) echo "Unsupported architecture: $(uname -m)" >&2; exit 1 ;;
esac

log "Installing Helm $HELM_VERSION (linux-${HELM_ARCH})"
if ! command -v helm >/dev/null 2>&1; then
  curl -fsSL --retry 3 -o "$LAB_DIR/tmp/helm.tar.gz" \
    "https://get.helm.sh/helm-${HELM_VERSION}-linux-${HELM_ARCH}.tar.gz"
  tar -xzf "$LAB_DIR/tmp/helm.tar.gz" -C "$LAB_DIR/tmp"
  install -m 0755 "$LAB_DIR/tmp/linux-${HELM_ARCH}/helm" /usr/local/bin/helm
  rm -rf "$LAB_DIR/tmp/linux-${HELM_ARCH}" "$LAB_DIR/tmp/helm.tar.gz"
fi
helm version --short

log "Configuring the jetstack Helm repository for candidate"
sudo -u candidate -H helm repo add jetstack https://charts.jetstack.io >/dev/null 2>&1 || true
sudo -u candidate -H helm repo update >/dev/null

log "Installing metrics-server v0.9.2 with kubelet TLS verification handled"
kubectl apply -f /lab/manifests/upstream/metrics-server.yaml >/dev/null
kubectl -n kube-system rollout status deployment/metrics-server --timeout=300s

log "Installing Gateway API standard CRDs"
kubectl apply -f /lab/manifests/upstream/nginx-gateway-crds.yaml >/dev/null
kubectl wait --for=condition=Established crd/gatewayclasses.gateway.networking.k8s.io crd/gateways.gateway.networking.k8s.io crd/httproutes.gateway.networking.k8s.io --timeout=120s

log "Installing NGINX Gateway Fabric $NGINX_GATEWAY_VERSION"
if ! helm -n nginx-gateway status ngf >/dev/null 2>&1; then
  helm install ngf "oci://ghcr.io/nginx/charts/nginx-gateway-fabric" \
    --version "$NGINX_GATEWAY_VERSION" --create-namespace -n nginx-gateway \
    --set nginx.service.type=NodePort --wait --timeout 10m >/dev/null
fi
kubectl -n nginx-gateway rollout status deployment/ngf-nginx-gateway-fabric --timeout=300s
kubectl wait --for=condition=Accepted gatewayclass/nginx --timeout=120s

log "Building CKA worker images unless already present"
if ! docker image inspect cka-worker:1.37.4 >/dev/null 2>&1 || ! docker image inspect cka-worker:1.36.8 >/dev/null 2>&1; then
  PUB=$(cat /home/candidate/.ssh/id_ed25519.pub)
  docker build -t cka-worker:1.37.4 \
    --build-arg KUBEADM_VERSION=1.37.4-1.1 \
    --build-arg KUBELET_VERSION=1.37.4-1.1 \
    --build-arg KUBECTL_VERSION=1.37.4-1.1 \
    --build-arg SSH_PUBKEY="$PUB" /lab/setup/cka-node >/dev/null
  docker build -t cka-worker:1.36.8 \
    --build-arg KUBEADM_VERSION=1.37.4-1.1 \
    --build-arg KUBELET_VERSION=1.36.8-1.1 \
    --build-arg KUBECTL_VERSION=1.36.8-1.1 \
    --build-arg SSH_PUBKEY="$PUB" /lab/setup/cka-node >/dev/null
fi

# Avoid inotify exhaustion in containerd (common when several kind-like node
# containers share one kernel).
printf '%s\n' 'fs.inotify.max_user_instances = 4096' 'fs.inotify.max_user_watches = 1048576' \
  > /etc/sysctl.d/99-container-nodes.conf
sysctl --system >/dev/null

log "Preparing shared prewarm archive path and starting workers"
mkdir -p "$LAB_DIR/prewarm"
bash /lab/setup/cka-nodes.sh ensure

if [[ ! -s "$LAB_DIR/prewarm/images.tar" ]]; then
  log "Exporting prewarm archive from labs-worker-1"
  IMAGES="docker.io/library/busybox:1 docker.io/library/nginx:1-alpine docker.io/library/nginx:1.30-alpine docker.io/library/nginx:1.31-alpine docker.io/library/httpd:2-alpine docker.io/library/bash:5 registry.k8s.io/pause:3.10 registry.k8s.io/pause:3.10.2"
  docker exec labs-worker-1 ctr -n k8s.io images export /tmp/prewarm-images.tar $IMAGES >/dev/null 2>&1 || true
  if docker exec labs-worker-1 test -f /tmp/prewarm-images.tar; then
    docker exec labs-worker-1 cat /tmp/prewarm-images.tar > "$LAB_DIR/prewarm/images.tar"
    chmod 644 "$LAB_DIR/prewarm/images.tar"
    docker exec labs-worker-1 rm -f /tmp/prewarm-images.tar
  fi
fi

log "CKA shared prerequisites are ready"
kubectl get crd | grep -E 'cert-manager|gateway.networking' | head -15 || true
kubectl top nodes 2>/dev/null || true
