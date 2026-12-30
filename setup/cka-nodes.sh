#!/usr/bin/env bash
# Manage the lightweight CKA worker nodes (privileged systemd containers).
# Usage: sudo cka-nodes.sh ensure|reset-candidate|status
set -Eeuo pipefail

ACTION="${1:-ensure}"
NODE_IP="${NODE_IP:-$(ip route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="src"){print $(i+1); exit}}')}"
export KUBECONFIG=/etc/kubernetes/admin.conf
NETWORK=cka-lab-net
JOINED_NODES=(labs-worker-1 labs-worker-2)
CANDIDATE_NODE=labs-staged
PREWARM_IMAGES=(
  docker.io/library/busybox:1
  docker.io/library/nginx:1-alpine
  docker.io/library/nginx:1.30-alpine
  docker.io/library/nginx:1.31-alpine
  docker.io/library/httpd:2-alpine
  docker.io/library/bash:5
  registry.k8s.io/pause:3.10
)

log() { printf '\n[cka-nodes] %s\n' "$*"; }

worker_port() {
  case "$1" in
    labs-worker-1) echo 2221 ;;
    labs-worker-2) echo 2222 ;;
    labs-staged) echo 2223 ;;
    *) echo "unknown node $1" >&2; return 1 ;;
  esac
}

worker_ip() {
  case "$1" in
    labs-worker-1) echo 172.30.0.11 ;;
    labs-worker-2) echo 172.30.0.12 ;;
    labs-staged) echo 172.30.0.13 ;;
    *) echo "unknown node $1" >&2; return 1 ;;
  esac
}

ensure_network() {
  if ! docker network inspect "$NETWORK" >/dev/null 2>&1; then
    docker network create --driver bridge --subnet 172.30.0.0/24 --gateway 172.30.0.1 "$NETWORK" >/dev/null
  fi
}

ensure_node_ssh_config() {
  # House-level aliases and the ssh config used from inside the VM.
  if ! grep -q 'cka9412' /etc/hosts; then
    printf '\n127.0.0.1 cka9412 cka7968 cka3962 cka2556 cka5774 r500.gateway\n' >> /etc/hosts
  fi
  if ! grep -q '^127.0.0.1 .*titan.galaxy.mine' /etc/hosts; then
    printf '127.0.0.1 titan.galaxy.mine registry.labs.local r500.gateway\n' >> /etc/hosts
  fi
  if ! grep -q '^127.0.0.1 .*secure-ingress.test' /etc/hosts; then
    printf '127.0.0.1 cks3477 cks8930 cks5608 cks7262 cks2546 cks4024 secure-ingress.test\n' >> /etc/hosts
  fi
  install -d -o candidate -g candidate -m 700 /home/candidate/.ssh
  cat > /home/candidate/.ssh/config <<'EOF'
Host labs-control ckad7326 ckad9043 cka9412 cka7968 cka3962 cka2556 cka5774 titan.galaxy.mine
  User candidate
  StrictHostKeyChecking accept-new
  LogLevel ERROR

Host labs-worker-1 labs-worker-1
  HostName 127.0.0.1
  Port 2221
  User candidate
  StrictHostKeyChecking no
  UserKnownHostsFile /dev/null
  LogLevel ERROR

Host labs-worker-2
  HostName 127.0.0.1
  Port 2222
  User candidate
  StrictHostKeyChecking no
  UserKnownHostsFile /dev/null
  LogLevel ERROR

Host labs-staged
  HostName 127.0.0.1
  Port 2223
  User candidate
  StrictHostKeyChecking no
  UserKnownHostsFile /dev/null
  LogLevel ERROR

Host cks3477 cks8930 cks5608 cks7262 cks2546 cks4024
  HostName 127.0.0.1
  User candidate
  StrictHostKeyChecking no
  UserKnownHostsFile /dev/null
  LogLevel ERROR
EOF
  chown candidate:candidate /home/candidate/.ssh/config
  chmod 600 /home/candidate/.ssh/config
}

wait_systemd() {
  local name="$1"
  for _ in $(seq 1 60); do
    case "$(docker exec "$name" systemctl is-system-running 2>/dev/null || true)" in
      running|degraded) return 0 ;;
    esac
    sleep 1
  done
  echo "Timed out waiting for systemd in $name" >&2
  docker exec "$name" systemctl --failed --no-pager >&2 || true
  return 1
}

fix_registry_hosts() {
  # /etc/hosts inside the worker is a bind mount: sed -i cannot replace it.
  # Read/filter into /tmp, then truncate-write the original file.
  local name="$1"
  docker exec "$name" sh -c "grep -v registry.labs.local /etc/hosts > /tmp/klab.hosts; printf '%s registry.labs.local\\n' '${NODE_IP}' >> /tmp/klab.hosts; cat /tmp/klab.hosts > /etc/hosts" >/dev/null 2>&1 || true
}

start_container() {
  local name="$1" image="$2"
  ensure_network
  if docker container inspect "$name" >/dev/null 2>&1; then
    docker start "$name" >/dev/null 2>&1 || true
  else
    docker run -d \
      --name "$name" --hostname "$name" \
      --restart=always --privileged --cgroupns=private \
      --security-opt seccomp=unconfined --security-opt apparmor=unconfined \
      --tmpfs /run --tmpfs /tmp \
      --volume "${name}-var:/var" \
      --volume /lib/modules:/lib/modules:ro \
      --volume /boot:/boot:ro \
      --volume /opt/k8s-learning-lab/prewarm:/opt/k8s-learning-lab/prewarm:ro \
      --network "$NETWORK" --ip "$(worker_ip "$name")" \
      -p "127.0.0.1:$(worker_port "$name"):22" \
      --add-host "registry.labs.local:${NODE_IP}" \
      --sysctl net.ipv4.ip_forward=1 \
      "$image" /sbin/init >/dev/null
  fi
  wait_systemd "$name"
  fix_registry_hosts "$name"
  docker exec -i "$name" bash -s < /lab/setup/containerd-insecure-registry.sh
}

prewarm_node() {
  # seed CKA/CKAD workload images into each worker's containerd k8s.io namespace.
  # In particular this is required for the CKAD imagePullPolicy: Never exercise
  # after a third worker joins the cluster.
  local name="$1" image
  if docker exec "$name" ctr -n k8s.io images ls -q 2>/dev/null | grep -qx 'docker.io/library/bash:5'; then
    return 0
  fi
  if docker exec "$name" test -f /opt/k8s-learning-lab/prewarm/images.tar; then
    if docker exec "$name" ctr -n k8s.io images import /opt/k8s-learning-lab/prewarm/images.tar >/dev/null 2>&1; then
      return 0
    fi
    echo "warning: could not import the prewarm archive on $name; trying the registry" >&2
  fi
  for image in "${PREWARM_IMAGES[@]}"; do
    if docker exec "$name" ctr -n k8s.io images ls -q 2>/dev/null | grep -qx "$image"; then
      continue
    fi
    # The host Docker daemon is configured with a Docker Hub pull-through
    # mirror. Pull there, then import the tar into the worker's containerd so
    # worker pulls do not hit Docker Hub's anonymous 429 limit on a fresh VM.
    if docker image inspect "$image" >/dev/null 2>&1 || docker pull "$image" >/dev/null 2>&1; then
      docker save "$image" | docker exec -i "$name" ctr -n k8s.io images import - >/dev/null 2>&1 || \
        echo "warning: could not import $image on $name" >&2
    else
      docker exec "$name" ctr -n k8s.io images pull "$image" >/dev/null 2>&1 || \
        echo "warning: could not pre-pull $image on $name" >&2
    fi
  done
}

delete_stale_node() {
  local name="$1"
  if kubectl get node "$name" >/dev/null 2>&1; then
    log "Removing stale Node object $name"
    kubectl delete node "$name" --ignore-not-found >/dev/null
  fi
  if kubectl get csr -o json 2>/dev/null | jq -e --arg n "system:node:${name}" '.items[]? | select(.spec.username == $n)' >/dev/null 2>&1; then
    while read -r csr; do
      [[ -n "$csr" ]] && kubectl delete csr "$csr" --ignore-not-found >/dev/null 2>&1 || true
    done < <(kubectl get csr -o json | jq -r --arg n "system:node:${name}" '.items[]? | select(.spec.username == $n) | .metadata.name')
  fi
}

node_ready() {
  local name="$1"
  [[ "$(kubectl get node "$name" -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}' 2>/dev/null || true)" == "True" ]]
}

join_worker() {
  local name="$1"
  if node_ready "$name"; then
    log "$name is already joined and Ready"
    return 0
  fi
  if kubectl get node "$name" >/dev/null 2>&1; then
    log "Waiting for existing Node $name to become Ready"
    for _ in $(seq 1 90); do node_ready "$name" && return 0; sleep 2; done
    log "Existing Node $name is stale; replacing its container"
    docker rm -f "$name" >/dev/null 2>&1 || true
    docker volume rm "${name}-var" >/dev/null 2>&1 || true
    delete_stale_node "$name"
  fi
  start_container "$name" "cka-worker:1.37.4"
  prewarm_node "$name"
  log "Joining $name to the cluster"
  local join_cmd
  join_cmd=$(kubeadm token create --print-join-command)
  docker exec "$name" bash -lc "$join_cmd" >/tmp/"$name"-join.log 2>&1 || {
    tail -40 /tmp/"$name"-join.log >&2
    return 1
  }
  for _ in $(seq 1 120); do
    node_ready "$name" && { log "$name is Ready"; return 0; }
    sleep 2
  done
  kubectl describe node "$name" >&2 || true
  return 1
}

ensure_joined() {
  for name in "${JOINED_NODES[@]}"; do
    start_container "$name" "cka-worker:1.37.4"
    prewarm_node "$name"
    join_worker "$name"
  done
}

ensure_candidate() {
  local name="$CANDIDATE_NODE"
  if ! docker container inspect "$name" >/dev/null 2>&1; then
    start_container "$name" "cka-worker:1.36.8"
    prewarm_node "$name"
  else
    docker start "$name" >/dev/null 2>&1 || true
    wait_systemd "$name"
  fi
  fix_registry_hosts "$name"
}

reset_candidate() {
  local name="$CANDIDATE_NODE"
  log "Resetting $name to the unjoined Kubernetes 1.36.8 starting state"
  delete_stale_node "$name"
  docker rm -f "$name" >/dev/null 2>&1 || true
  docker volume rm "${name}-var" >/dev/null 2>&1 || true
  start_container "$name" "cka-worker:1.36.8"
  prewarm_node "$name"
  if node_ready "$name" 2>/dev/null; then
    echo "$name unexpectedly joined the cluster again" >&2
    exit 1
  fi
  log "$name is unjoined, SSH-ready, and running kubelet 1.36.8"
}

ensure_controlplane_taint() {
  # Keep scenario Pods on the worker nodes. The DaemonSet question explicitly
  # requires tolerating this taint to reach the control plane.
  kubectl taint nodes labs-control node-role.kubernetes.io/control-plane:NoSchedule --overwrite >/dev/null 2>&1 || true
}

ensure_cks_apparmor_mount() {
  # The CKS AppArmor exercise loads a profile from inside the worker container.
  # Docker restarts lose this mount even though the securityfs is shared with
  # the host, so restore it whenever the worker infrastructure is ensured.
  if docker inspect labs-worker-1 >/dev/null 2>&1; then
    docker exec labs-worker-1 sh -c 'mountpoint -q /sys/kernel/security || mount -t securityfs securityfs /sys/kernel/security' >/dev/null 2>&1 || true
  fi
}

case "$ACTION" in
  ensure)
    ensure_node_ssh_config
    ensure_network
    ensure_controlplane_taint
    ensure_joined
    ensure_candidate
    ensure_cks_apparmor_mount
    log "CKA worker nodes are ready"
    kubectl get nodes -o wide
    ssh -o BatchMode=yes labs-worker-1 'hostname; kubelet --version' 2>/dev/null || true
    ssh -o BatchMode=yes labs-worker-2 'hostname; kubelet --version' 2>/dev/null || true
    ssh -o BatchMode=yes labs-staged 'hostname; kubelet --version' 2>/dev/null || true
    ;;
  reset-candidate)
    ensure_node_ssh_config
    ensure_network
    reset_candidate
    ;;
  status)
    kubectl get nodes -o wide
    docker ps -a --filter name=cka --format '{{.Names}}\t{{.Status}}'
    ;;
  *)
    echo "Usage: cka-nodes.sh ensure|reset-candidate|status" >&2
    exit 1
    ;;
esac
