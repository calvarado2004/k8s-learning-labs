#!/usr/bin/env bash
# K8s Learning Labs — host-side lifecycle helper.
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

LIMA_VERSION="2.3.2"
VM_NAME="${K8S_LAB_VM:-k8s-learning-lab}"
PORT="${K8S_LAB_PORT:-8877}"
NOVNC_HOST_PORT="${K8S_LAB_NOVNC_PORT:-16082}"
NAMESPACE="${K8S_LAB_NAMESPACE:-k8s-learning-labs}"
PLATFORM="${K8S_LAB_PLATFORM:-}"
if [[ -z "$PLATFORM" ]]; then
  if [[ "$(uname -s)" == "Linux" ]]; then
    # Three support paths: lima (macOS), kvm (local Linux desktop) and
    # openshift (KubeVirt deployment).  On Linux prefer the OpenShift flow only
    # when the k8s-learning-lab Route is visible to oc; otherwise use KVM.
    if command -v oc >/dev/null 2>&1 && timeout 8 oc get route k8s-learning-lab -n "$NAMESPACE" >/dev/null 2>&1; then
      PLATFORM=openshift
    else
      PLATFORM=kvm
    fi
  else
    PLATFORM=lima
  fi
fi
case "$PLATFORM" in
  openshift|kubevirt)
    PLATFORM=openshift
    URL="${K8S_LAB_URL:-$(oc get route k8s-learning-lab -n "$NAMESPACE" -o jsonpath='https://{.spec.host}' 2>/dev/null || true)}"
    CURL_OPTS=(-kfsS)
    ;;
  kvm|libvirt|qemu)
    PLATFORM=kvm
    URL="http://127.0.0.1:${PORT}"
    CURL_OPTS=(-fsS)
    ;;
  lima)
    URL="http://127.0.0.1:${PORT}"
    CURL_OPTS=(-fsS)
    ;;
  *)
    printf 'Unknown K8S_LAB_PLATFORM=%s (use lima, kvm or openshift)\n' "$PLATFORM" >&2
    exit 1
    ;;
esac
export K8S_LAB_PLATFORM="$PLATFORM"
KVM_URI="${K8S_LAB_LIBVIRT_URI:-qemu:///system}"
KVM_DIR="${K8S_LAB_KVM_DIR:-$HOME/.local/share/k8s-learning-labs/kvm}"
KVM_PY="${K8S_LAB_PYTHON:-python3}"
LIMACTL="$ROOT/.tools/bin/limactl"
RUN_DIR="$ROOT/.run"
STATE_DIR="$ROOT/.state"
SETUP_FILE="$STATE_DIR/setup.json"
mkdir -p "$RUN_DIR" "$STATE_DIR"

say() { printf '\033[1;36m[k8s-learning-lab]\033[0m %s\n' "$*"; }
upper() { printf '%s' "$1" | tr '[:lower:]' '[:upper:]'; }
fail() { printf '\033[1;31m[k8s-learning-lab]\033[0m %s\n' "$*" >&2; exit 1; }

setup_write() {
  local state="$1" step="$2" total="$3" title="$4" detail="$5"
  "$ROOT/.venv/bin/python" - "$SETUP_FILE" "$state" "$step" "$total" "$title" "$detail" <<'PY'
import json
import os
import sys
import time

path, state, step, total, title, detail = sys.argv[1:7]
now = int(time.time() * 1000)
try:
    previous = json.loads(open(path).read())
except Exception:
    previous = {}
started = previous.get("startedAt", now) if previous.get("state") in ("starting", "provisioning") else now
payload = {
    "state": state, "step": int(step), "total": int(total),
    "title": title, "detail": detail, "startedAt": started, "updatedAt": now,
}
tmp = path + ".tmp"
with open(tmp, "w") as handle:
    handle.write(json.dumps(payload) + "\n")
os.replace(tmp, path)
PY
}

setup_clear() { rm -f "$SETUP_FILE"; }

setup_provision_line() {
  local line="$1" clean detail
  clean=$(printf '%s' "$line" | LC_ALL=C sed -E $'s/\x1B\\[[0-9;]*[mK]//g')
  if [[ "$clean" == \[*\]* ]]; then
    detail="${clean##*] }"
    if [[ -n "$detail" ]]; then
      setup_write "provisioning" 2 6 "Installing Kubernetes 1.37.4" "$detail"
    fi
  fi
}

run_provision_with_progress() {
  local line rc
  "$LIMACTL" shell "$VM_NAME" -- sudo bash /lab/setup/provision.sh 2>&1 | \
    while IFS= read -r line; do
      printf '%s\n' "$line"
      setup_provision_line "$line"
    done
  rc=${PIPESTATUS[0]}
  return "$rc"
}

ensure_arch() {
  [[ "$(uname -s)" == "Darwin" && "$(uname -m)" == "arm64" ]] || \
    fail "This VM profile is for Apple Silicon macOS (Darwin arm64)."
}

kvm_ctl() { "$KVM_PY" "$ROOT/tools/kvm_vm.py" "$@"; }

ensure_kvm_tools() {
  local missing=() t
  for t in virsh qemu-img cloud-localds ssh-keygen ssh; do
    command -v "$t" >/dev/null 2>&1 || missing+=("$t")
  done
  if (( ${#missing[@]} > 0 )); then
    fail "Missing KVM tools: ${missing[*]}. Fedora: sudo dnf install libvirt-client libvirt-daemon-kvm qemu-kvm cloud-utils-cloud-localds genisoimage; Debian/Ubuntu: sudo apt install libvirt-clients libvirt-daemon-system qemu-system-x86 qemu-utils cloud-image-utils genisoimage"
  fi
  virsh -c "$KVM_URI" uri >/dev/null 2>&1 || \
    fail "Cannot connect to libvirt at $KVM_URI. Add your user to the libvirt group (then log in again) or set K8S_LAB_LIBVIRT_URI."
}

ensure_lima() {
  if [[ "$PLATFORM" == "kvm" ]]; then ensure_kvm_tools; return; fi
  [[ "$PLATFORM" == "lima" ]] || return 0
  if [[ -x "$LIMACTL" ]]; then return; fi
  ensure_arch
  say "Downloading Lima ${LIMA_VERSION} (one-time, ~50 MB)"
  mkdir -p "$ROOT/.tools/downloads"
  local archive="lima-${LIMA_VERSION}-Darwin-arm64.tar.gz"
  local base="https://github.com/lima-vm/lima/releases/download/v${LIMA_VERSION}"
  curl -fL --retry 3 -o "$ROOT/.tools/downloads/$archive" "$base/$archive"
  curl "${CURL_OPTS[@]}"L --retry 3 -o "$ROOT/.tools/downloads/SHA256SUMS.lima" "$base/SHA256SUMS"
  local expected actual
  expected=$(awk -v n="$archive" '$2==n {print $1}' "$ROOT/.tools/downloads/SHA256SUMS.lima")
  actual=$(shasum -a 256 "$ROOT/.tools/downloads/$archive" | awk '{print $1}')
  [[ -n "$expected" && "$expected" == "$actual" ]] || fail "Lima download checksum did not match"
  tar -xzf "$ROOT/.tools/downloads/$archive" -C "$ROOT/.tools"
  "$LIMACTL" --version
}

ensure_venv() {
  if [[ -x "$ROOT/.venv/bin/python" ]] && "$ROOT/.venv/bin/python" -c 'import fastapi, uvicorn' >/dev/null 2>&1; then return; fi
  say "Installing Python web dependencies into .venv"
  python3 -m venv "$ROOT/.venv"
  "$ROOT/.venv/bin/python" -m pip install --quiet --upgrade pip
  "$ROOT/.venv/bin/pip" install --quiet -r "$ROOT/requirements.txt"
}

vm_list_line() { "$LIMACTL" list "$VM_NAME" 2>/dev/null | tail -1 || true; }
vm_exists() {
  if [[ "$PLATFORM" == "kvm" ]]; then kvm_ctl exists >/dev/null 2>&1; return; fi
  [[ -f "$HOME/.lima/$VM_NAME/lima.yaml" ]]
}
vm_running() {
  if [[ "$PLATFORM" == "kvm" ]]; then [[ "$(kvm_ctl state 2>/dev/null || true)" == "running" ]]; return; fi
  "$LIMACTL" list "$VM_NAME" 2>/dev/null | grep -q 'Running'
}
vm_exec() {
  if [[ "$PLATFORM" == "kvm" ]]; then kvm_ctl ssh -- "$@"; return; fi
  "$LIMACTL" shell "$VM_NAME" -- "$@"
}

web_pid() {
  [[ -f "$RUN_DIR/web.pid" ]] || return 1
  local pid; pid=$(cat "$RUN_DIR/web.pid")
  [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null && printf '%s\n' "$pid"
}
web_up() { [[ -n "$URL" ]] && curl "${CURL_OPTS[@]}" --max-time 2 "$URL/api/health" >/dev/null 2>&1; }

require_openshift() {
  command -v oc >/dev/null 2>&1 || fail "the OpenShift CLI (oc) is required for K8S_LAB_PLATFORM=openshift"
  oc whoami >/dev/null 2>&1 || fail "not logged in to OpenShift (run oc login)"
}
oc_web_url() { oc get route k8s-learning-lab -n "$NAMESPACE" -o jsonpath='https://{.spec.host}' 2>/dev/null || true; }
oc_web_pod() {
  oc get pods -n "$NAMESPACE" -l app=k8s-learning-lab-web --field-selector=status.phase=Running \
    -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true
}

active_lab_id() {
  if [[ "$PLATFORM" == "openshift" ]]; then
    local value=""
    if [[ -n "$URL" ]]; then
      value=$(curl "${CURL_OPTS[@]}" --max-time 10 "$URL/api/labs" 2>/dev/null | \
        /usr/bin/python3 -c 'import json,sys; print(json.load(sys.stdin).get("active",""))' 2>/dev/null || true)
    fi
    printf '%s\n' "${value:-ckad}"
    return
  fi
  if [[ -f "$STATE_DIR/active-lab.txt" ]]; then
    cat "$STATE_DIR/active-lab.txt"
  elif vm_exists && vm_running; then
    vm_exec cat /opt/k8s-learning-lab/active-lab 2>/dev/null || echo ckad
  else
    echo ckad
  fi
}

wait_for_cluster() {
  say "Waiting for the Kubernetes API"
  for _ in $(seq 1 90); do
    if vm_exec kubectl get --raw=/readyz >/dev/null 2>&1; then return 0; fi
    sleep 2
  done
  return 1
}

wait_for_startup_settle() {
  # After a VM power cycle the API can answer a few seconds before kubelet has
  # restarted the infrastructure workloads. Do not look at learner workloads:
  # a learner may have intentionally left one of them broken.
  say "Waiting for the seeded workloads to settle after boot"
  for _ in $(seq 1 60); do
    if vm_exec bash -lc 'export KUBECONFIG=/home/candidate/.kube/config
      kubectl get --raw=/readyz >/dev/null 2>&1 &&
      [ "$(kubectl get nodes --no-headers 2>/dev/null | awk "\$2==\"Ready\"" | wc -l)" -ge 3 ] &&
      kubectl -n kube-system rollout status daemonset/cilium --timeout=1s >/dev/null 2>&1 &&
      kubectl -n ingress-nginx rollout status deployment/ingress-nginx-controller --timeout=1s >/dev/null 2>&1 &&
      kubectl -n nginx-gateway rollout status deployment/ngf-nginx-gateway-fabric --timeout=1s >/dev/null 2>&1'; then
      return 0
    fi
    sleep 2
  done
  return 0
}

start_web() {
  if [[ "$PLATFORM" == "openshift" ]]; then
    require_openshift
    URL="${URL:-$(oc_web_url)}"
    [[ -n "$URL" ]] || fail "No k8s-learning-lab Route in $NAMESPACE; run deploy/openshift/deploy.sh"
    if web_up; then say "Web UI already running: $URL"; return; fi
    say "Scaling the OpenShift web Deployment up"
    oc scale deployment/k8s-learning-lab-web -n "$NAMESPACE" --replicas=1 >/dev/null || fail "Could not scale the web Deployment"
    for _ in $(seq 1 60); do
      if web_up; then say "Web UI ready: $URL"; return; fi
      sleep 2
    done
    fail "The OpenShift web Deployment did not become ready"
  fi
  mkdir -p "$RUN_DIR" "$STATE_DIR"
  if web_up; then
    say "Web UI already running: $URL"
    return
  fi
  # Clear a stale pid file from a previous run.
  if [[ -f "$RUN_DIR/web.pid" ]] && ! web_pid >/dev/null; then rm -f "$RUN_DIR/web.pid"; fi
  ensure_venv
  say "Starting the web UI on $URL"
  nohup "$ROOT/.venv/bin/python" -m uvicorn app.server:app \
    --host 127.0.0.1 --port "$PORT" > "$RUN_DIR/web.log" 2>&1 < /dev/null &
  echo $! > "$RUN_DIR/web.pid"
  for _ in $(seq 1 30); do
    if web_up; then say "Web UI ready: $URL"; return; fi
    sleep 1
  done
  tail -30 "$RUN_DIR/web.log" >&2 || true
  fail "The web UI did not start"
}

cmd_up_openshift() {
  require_openshift
  if ! oc get deployment k8s-learning-lab-web -n "$NAMESPACE" >/dev/null 2>&1; then
    say "First run: deploying the web UI and the KubeVirt VM template on OpenShift"
    "$ROOT/deploy/openshift/deploy.sh"
  fi
  start_web
  local lab rc=0
  lab=$(active_lab_id)
  say "Activating $(upper "$lab") 2026 through the web UI (KubeVirt VM + cluster seed)"
  curl "${CURL_OPTS[@]}" --max-time 2400 -X POST "$URL/api/labs/$lab/activate" >/dev/null || rc=$?
  (( rc == 0 )) || fail "Activation failed; inspect: oc logs deployment/k8s-learning-lab-web -n $NAMESPACE"
  "$KVM_PY" "$ROOT/tools/lab_image.py" autosave >/dev/null 2>&1 || true
  local novnc_host
  novnc_host=$(oc get route k8s-learning-lab-novnc -n "$NAMESPACE" -o jsonpath='{.spec.host}' 2>/dev/null || true)
  printf '\n  K8s Learning Labs is ready\n  UI:       %s\n  noVNC:    https://%s/vnc.html\n  Active:   %s 2026\n  VM:       %s (KubeVirt, namespace %s)\n  SSH:      %s ssh\n\n' \
    "$URL" "$novnc_host" "$(upper "$lab")" "$VM_NAME" "$NAMESPACE" "$ROOT/lab.sh"
}

cmd_up_kvm() {
  ensure_venv
  ensure_kvm_tools
  local was_running=0
  if vm_exists && vm_running; then was_running=1; fi
  if [[ "$was_running" == "0" && ! -f "$STATE_DIR/active-lab.txt" ]]; then
    printf 'ckad\n' > "$STATE_DIR/active-lab.txt"
  fi
  if [[ "$was_running" == "1" ]]; then setup_clear; fi
  start_web
  if [[ "$was_running" == "0" ]]; then
    setup_write "starting" 1 6 "Creating the lab VM" "Creating the Ubuntu 24.04 KVM virtual machine (libvirt)"
  fi
  say "Ensuring the KVM lab VM $VM_NAME (libvirt, Ubuntu 24.04, 4 vCPU, 8 GiB, 50 GiB)"
  if ! kvm_ctl ensure --timeout "${K8S_LAB_KVM_TIMEOUT:-1800}"; then
    setup_write "failed" 2 6 "KVM VM preparation failed" "Inspect the terminal and libvirt logs, then retry"
    fail "The KVM VM could not be prepared"
  fi
  "$KVM_PY" "$ROOT/tools/lab_image.py" autosave >/dev/null 2>&1 || true
  setup_clear
  start_desktop_tunnel
  local version active_lab_label
  version=$(vm_exec kubectl version -o json 2>/dev/null | /usr/bin/python3 -c 'import json,sys; print(json.load(sys.stdin)["serverVersion"]["gitVersion"])' 2>/dev/null || true)
  active_lab_label=$( { vm_exec cat /opt/k8s-learning-lab/active-lab 2>/dev/null || echo ckad; } | tr '[:lower:]' '[:upper:]')
  printf '\n  K8s Learning Labs is ready\n  UI:       %s\n  Active:   %s 2026\n  SSH:      %s ssh\n  K8s:      %s on labs-control (KVM)\n\n' "$URL" "${active_lab_label:-CKAD}" "$ROOT/lab.sh" "${version:-v1.37.4}"
}

cmd_up() {
  if [[ "$PLATFORM" == "openshift" ]]; then cmd_up_openshift "$@"; return; fi
  if [[ "$PLATFORM" == "kvm" ]]; then cmd_up_kvm "$@"; return; fi
  ensure_arch
  ensure_lima
  ensure_venv
  local was_running=0
  if vm_exists && vm_running; then was_running=1; fi
  if [[ "$was_running" == "0" && ! -f "$STATE_DIR/active-lab.txt" ]]; then
    printf 'ckad\n' > "$STATE_DIR/active-lab.txt"
  fi
  if [[ "$was_running" == "1" ]]; then setup_clear; fi

  # Start the launcher before building so the browser can follow build steps.
  start_web
  if [[ "$was_running" == "0" ]]; then
    setup_write "starting" 1 6 "Creating the lab VM" "Starting the Ubuntu 24.04 virtual machine"
  fi
  if ! vm_exists; then
    say "Creating Lima VM k8s-learning-lab (Ubuntu 24.04, 4 vCPU, 8 GiB, 50 GiB)"
    "$LIMACTL" create --tty=false --name "$VM_NAME" "$ROOT/lima/ckad.yaml"
    LIMA_GOLDEN_DIR="${K8S_LAB_LIMA_GOLDEN_DIR:-$HOME/.local/share/k8s-learning-labs/lima-golden}"
    if [[ -f "$LIMA_GOLDEN_DIR/disk" && -f "$LIMA_GOLDEN_DIR/golden.json" ]]; then
      say "Restoring the provisioned golden disk (skips first-boot provisioning)"
      rm -f "$HOME/.lima/$VM_NAME/disk"
      cp -c "$LIMA_GOLDEN_DIR/disk" "$HOME/.lima/$VM_NAME/disk" 2>/dev/null || \
        cp "$LIMA_GOLDEN_DIR/disk" "$HOME/.lima/$VM_NAME/disk"
    fi
  fi
  "$LIMACTL" start --tty=false "$VM_NAME" >/dev/null
  if ! vm_exec test -f /opt/k8s-learning-lab/provisioned >/dev/null 2>&1; then
    say "First boot: provisioning Kubernetes 1.37.4, Docker, ingress-nginx and the 17 scenarios"
    if [[ "$was_running" == "0" ]]; then
      setup_write "provisioning" 2 6 "Installing Kubernetes 1.37.4" "Preparing the virtual machine"
    fi
    if ! run_provision_with_progress; then
      setup_write "failed" 2 6 "Provisioning failed" "Inspect the terminal log, then deploy from scratch again"
      fail "Provisioning failed"
    fi
  fi
  if [[ "$was_running" == "0" ]]; then
    setup_write "provisioning" 3 6 "Waiting for the Kubernetes API" "The control plane is coming online"
  fi
  if ! wait_for_cluster; then
    setup_write "failed" 3 6 "Kubernetes API did not become ready" "Inspect the terminal log, then retry"
    fail "Kubernetes API did not become ready"
  fi
  if [[ "$was_running" == "0" ]]; then
    setup_write "provisioning" 4 6 "Preparing the worker nodes" "Joining the worker containers to the cluster"
    say "Checking the worker-node containers"
    if ! vm_exec sudo bash /lab/setup/cka-nodes.sh ensure >/tmp/k8s-learning-lab-nodes.log 2>&1; then
      tail -40 /tmp/k8s-learning-lab-nodes.log >&2
      setup_write "failed" 4 6 "Worker nodes did not become ready" "Inspect the terminal log, then retry"
      fail "The worker nodes did not become ready"
    fi
    setup_write "provisioning" 5 6 "Waiting for seeded workloads" "The first lab is creating its initial resources"
    wait_for_startup_settle
    setup_write "provisioning" 6 6 "Starting the simulator" "The lab is almost ready"
  fi
  start_web
  setup_clear
  "$KVM_PY" "$ROOT/tools/lab_image.py" autosave >/dev/null 2>&1 || true
  start_desktop_tunnel
  local version
  version=$(vm_exec kubectl version -o json 2>/dev/null | /usr/bin/python3 -c 'import json,sys; print(json.load(sys.stdin)["serverVersion"]["gitVersion"])' 2>/dev/null || true)
  local active_lab_label
  active_lab_label=$( { vm_exec cat /opt/k8s-learning-lab/active-lab 2>/dev/null || echo ckad; } | tr '[:lower:]' '[:upper:]')
  printf '\n  K8s Learning Labs is ready\n  UI:       %s\n  Active:   %s 2026\n  SSH:      %s ssh\n  K8s:      %s on labs-control\n\n' "$URL" "${active_lab_label:-CKAD}" "$ROOT/lab.sh" "${version:-v1.37.4}"
}

stop_web() {
  if [[ "$PLATFORM" == "openshift" ]]; then
    require_openshift
    oc scale deployment/k8s-learning-lab-web -n "$NAMESPACE" --replicas=0 >/dev/null 2>&1 || true
    say "Scaled the OpenShift web Deployment to zero"
    return
  fi
  if [[ -f "$RUN_DIR/web.pid" ]]; then
    local pid
    pid=$(cat "$RUN_DIR/web.pid" 2>/dev/null || true)
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      for _ in $(seq 1 30); do
        kill -0 "$pid" 2>/dev/null || break
        sleep 0.2
      done
      say "Stopped the web UI"
    else
      say "The web UI was not running"
    fi
    rm -f "$RUN_DIR/web.pid"
  else
    say "The web UI was not running"
  fi
}

cmd_web() {
  local action="${1:-status}"
  if [[ "$PLATFORM" == "openshift" ]]; then
    case "$action" in
      start) require_openshift; start_web ;;
      stop) require_openshift; stop_web ;;
      restart) require_openshift; stop_web; start_web ;;
      status)
        require_openshift
        URL="${URL:-$(oc_web_url)}"
        oc get deployment k8s-learning-lab-web -n "$NAMESPACE" 2>&1 | tail -2
        if web_up; then printf 'Web UI: %s (running)\n' "$URL"; else printf 'Web UI: %s (not running)\n' "${URL:-not deployed}"; fi
        ;;
      logs) require_openshift; oc logs deployment/k8s-learning-lab-web -n "$NAMESPACE" --tail=80 ;;
      help|-h|--help) printf 'Usage: ./webui.sh [start|stop|restart|status|logs]\n' ;;
      *) fail "Usage: ./webui.sh [start|stop|restart|status|logs]" ;;
    esac
    return
  fi
  case "$action" in
    start) ensure_venv; start_web ;;
    stop) stop_web ;;
    restart) stop_web; ensure_venv; start_web ;;
    status)
      if web_up; then
        local pid
        pid=$(web_pid 2>/dev/null || true)
        printf 'Web UI: %s (running%s)\n' "$URL" "${pid:+, pid $pid}"
      else
        printf 'Web UI: %s (not running)\n' "$URL"
      fi
      ;;
    logs) cmd_logs ;;
    help|-h|--help) printf 'Usage: ./webui.sh [start|stop|restart|status|logs]\n' ;;
    *) fail "Usage: ./webui.sh [start|stop|restart|status|logs]" ;;
  esac
}

start_desktop_tunnel() {
  if [[ -f "$RUN_DIR/xfce-tunnel.pid" ]] && kill -0 "$(cat "$RUN_DIR/xfce-tunnel.pid")" 2>/dev/null; then
    return 0
  fi
  vm_running || return 0
  if [[ "$PLATFORM" == "kvm" ]]; then
    local ip ssh_bin
    ip=$(kvm_ctl ip 2>/dev/null || true)
    [[ -n "$ip" ]] || return 0
    ssh_bin=$(command -v ssh || true)
    [[ -n "$ssh_bin" ]] || return 0
    nohup "$ssh_bin" -i "$KVM_DIR/id_ed25519" -o BatchMode=yes -o IdentitiesOnly=yes \
      -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ExitOnForwardFailure=yes \
      -o ServerAliveInterval=30 -o LogLevel=ERROR \
      -N -L "127.0.0.1:${NOVNC_HOST_PORT}:127.0.0.1:6080" "candidate@$ip" \
      > "$RUN_DIR/xfce-tunnel.log" 2>&1 < /dev/null &
    echo $! > "$RUN_DIR/xfce-tunnel.pid"
    sleep 1
    if kill -0 "$(cat "$RUN_DIR/xfce-tunnel.pid")" 2>/dev/null; then
      say "XFCE desktop tunnel: http://127.0.0.1:${NOVNC_HOST_PORT}/vnc.html"
    else
      rm -f "$RUN_DIR/xfce-tunnel.pid"
      say "Warning: the XFCE noVNC tunnel did not start (see $RUN_DIR/xfce-tunnel.log)"
    fi
    return 0
  fi
  local ssh_config="$HOME/.lima/$VM_NAME/ssh.config"
  local ssh_bin
  ssh_bin=$(command -v ssh || true)
  [[ -n "$ssh_bin" && -f "$ssh_config" ]] || return 0
  nohup "$ssh_bin" -F "$ssh_config" -o BatchMode=yes -o ControlMaster=no \
    -o ControlPath=none -o ControlPersist=no -o ExitOnForwardFailure=yes -o LogLevel=ERROR \
    -N -L "127.0.0.1:${NOVNC_HOST_PORT}:127.0.0.1:6080" "lima-${VM_NAME}" \
    > "$RUN_DIR/xfce-tunnel.log" 2>&1 < /dev/null &
  echo $! > "$RUN_DIR/xfce-tunnel.pid"
  sleep 1
  if kill -0 "$(cat "$RUN_DIR/xfce-tunnel.pid")" 2>/dev/null; then
    say "XFCE desktop tunnel: http://127.0.0.1:${NOVNC_HOST_PORT}/vnc.html"
  else
    rm -f "$RUN_DIR/xfce-tunnel.pid"
    say "Warning: the XFCE noVNC tunnel did not start (see $RUN_DIR/xfce-tunnel.log)"
  fi
}

stop_desktop_tunnel() {
  if [[ -f "$RUN_DIR/xfce-tunnel.pid" ]]; then
    local pid
    pid=$(cat "$RUN_DIR/xfce-tunnel.pid" 2>/dev/null || true)
    [[ -n "$pid" ]] && kill "$pid" 2>/dev/null || true
    rm -f "$RUN_DIR/xfce-tunnel.pid"
  fi
}

cmd_down() {
  if [[ "$PLATFORM" == "openshift" ]]; then
    require_openshift
    URL="${URL:-$(oc_web_url)}"
    local stopped=0 lab
    if [[ -n "$URL" ]] && web_up; then
      lab=$(active_lab_id)
      if curl "${CURL_OPTS[@]}" --max-time 300 -X POST "$URL/api/labs/$lab/stop" >/dev/null 2>&1; then stopped=1; fi
    fi
    if (( stopped == 0 )) && oc get vm "$VM_NAME" -n "$NAMESPACE" >/dev/null 2>&1; then
      oc patch vm "$VM_NAME" -n "$NAMESPACE" --type merge -p '{"spec":{"runStrategy":"Halted"}}' >/dev/null 2>&1 && stopped=1
    fi
    stop_web
    if (( stopped == 1 )); then
      say "Stopped the KubeVirt VM and scaled the web UI to zero (disk, cluster and progress are preserved)"
    else
      say "No running lab VM was found; the web UI is scaled to zero"
    fi
    return
  fi
  if [[ "$PLATFORM" == "kvm" ]]; then
    setup_clear
    stop_desktop_tunnel
    stop_web
    if vm_exists; then
      if vm_running; then
        kvm_ctl stop || fail "Could not stop the KVM VM"
        say "Stopped the KVM VM (the disk, cluster and progress are preserved)"
      else
        say "The KVM VM is already stopped"
      fi
    else
      say "No k8s-learning-lab VM exists yet"
    fi
    return
  fi
  setup_clear
  stop_desktop_tunnel
  stop_web
  if vm_exists && vm_running; then
    ensure_lima
    "$LIMACTL" stop "$VM_NAME" >/dev/null
    say "Stopped the Lima VM (the disk, cluster and progress are preserved)"
  elif ! vm_exists; then
    say "No k8s-learning-lab VM exists yet"
  else
    say "The Lima VM is already stopped"
  fi
}

cmd_status() {
  if [[ "$PLATFORM" == "openshift" ]]; then
    require_openshift
    URL="${URL:-$(oc_web_url)}"
    printf 'Platform:  OpenShift Virtualization (KubeVirt)\n'
    printf 'Project:   %s\n' "$NAMESPACE"
    printf 'VM:        '
    oc get vm "$VM_NAME" -n "$NAMESPACE" --no-headers 2>/dev/null || printf 'not created\n'
    printf 'Web UI:    '
    if [[ -n "$URL" ]] && web_up; then
      printf '%s (running)\n' "$URL"
      printf 'Cluster:   '
      curl "${CURL_OPTS[@]}" --max-time 5 "$URL/api/health" | /usr/bin/python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("version") or d.get("cluster"), "\u2014", d.get("detail",""))' 2>/dev/null || echo unavailable
      printf 'Active:    '
      curl "${CURL_OPTS[@]}" --max-time 5 "$URL/api/labs" | /usr/bin/python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("active","unknown").upper())' 2>/dev/null || echo unknown
    else
      printf '%s (not running)\n' "${URL:-not deployed}"
    fi
    printf 'noVNC:     %s\n' "$(oc get route k8s-learning-lab-novnc -n "$NAMESPACE" -o jsonpath='{.spec.host}' 2>/dev/null || true)"
    printf 'Template:  %s (namespace %s)\n' k8s-learning-lab-vm "$NAMESPACE"
    return
  fi
  if [[ "$PLATFORM" == "kvm" ]]; then
    printf 'Lab:       %s\n' "$ROOT"
    printf 'Platform:  KVM (libvirt %s)\n' "$KVM_URI"
    printf 'VM:        %s (%s)\n' "$VM_NAME" "$(kvm_ctl state 2>/dev/null || echo unknown)"
    if web_up; then
      printf 'Web UI:    %s (running)\n' "$URL"
      printf 'Cluster:   '
      curl "${CURL_OPTS[@]}" --max-time 5 "$URL/api/health" | /usr/bin/python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("version") or d.get("cluster"), "\u2014", d.get("detail",""))' 2>/dev/null || echo unavailable
      printf 'Active:    '
      curl "${CURL_OPTS[@]}" --max-time 5 "$URL/api/labs" | /usr/bin/python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("active","unknown").upper())' 2>/dev/null || echo unknown
    else
      printf 'Web UI:    not running\n'
    fi
    if vm_running; then
      printf 'Kubernetes: '
      vm_exec kubectl version -o json 2>/dev/null | /usr/bin/python3 -c 'import json,sys; print(json.load(sys.stdin)["serverVersion"]["gitVersion"])' 2>/dev/null || true
      printf 'Node:      '
      vm_exec kubectl get nodes --no-headers 2>/dev/null | head -1 || true
    fi
    return
  fi
  printf 'Lab:       %s\n' "$ROOT"
  if [[ -x "$LIMACTL" ]]; then
    printf 'Lima:      %s\n' "$("$LIMACTL" --version)"
    if vm_exists; then
      printf 'VM:        %s\n' "$(vm_list_line)"
    else
      printf 'VM:        not created\n'
    fi
  else
    printf 'Lima:      not installed (./lab.sh up will fetch it)\n'
  fi
  if web_up; then
    printf 'Web UI:    %s (running)\n' "$URL"
    printf 'Cluster:   '
    curl "${CURL_OPTS[@]}" --max-time 5 "$URL/api/health" | /usr/bin/python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("version") or d.get("cluster"), "—", d.get("detail",""))' 2>/dev/null || echo unavailable
    printf 'Active:    '
    curl "${CURL_OPTS[@]}" --max-time 5 "$URL/api/labs" | /usr/bin/python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("active","unknown").upper())' 2>/dev/null || echo unknown
  else
    printf 'Web UI:    not running\n'
  fi
  if vm_exists && vm_running; then
    printf 'Kubernetes: '
    vm_exec kubectl version -o json 2>/dev/null | /usr/bin/python3 -c 'import json,sys; print(json.load(sys.stdin)["serverVersion"]["gitVersion"])' 2>/dev/null || true
    printf 'Node:      '
    vm_exec kubectl get nodes --no-headers 2>/dev/null | head -1 || true
  fi
}

cmd_switch() {
  local target="${1:-}"
  [[ "$target" == "ckad" || "$target" == "ckadb" || "$target" == "cka" || "$target" == "ckab" || "$target" == "cks" || "$target" == "cksb" ]] || fail "Usage: ./lab.sh switch <ckad|ckadb|cka|ckab|cks|cksb>"
  if [[ "$PLATFORM" == "openshift" ]]; then
    require_openshift
    URL="${URL:-$(oc_web_url)}"
    [[ -n "$URL" ]] || fail "The web Route is not available; run deploy/openshift/deploy.sh"
    if ! web_up; then start_web; fi
    say "Switching the active lab to $(upper "$target") 2026 (reseeds the cluster)"
    local result
    result=$(curl "${CURL_OPTS[@]}" --max-time 900 -X POST "$URL/api/labs/$target/activate") || \
      fail "Lab switch failed; inspect: oc logs deployment/k8s-learning-lab-web -n $NAMESPACE"
    printf '%s' "$result" | /usr/bin/python3 -c 'import json,sys; d=json.load(sys.stdin); print("Active lab:", (d.get("lab") or "").upper() or "unchanged")'
    printf 'Open: %s/lab/%s\n' "$URL" "$target"
    return
  fi
  ensure_lima
  if ! vm_running; then fail "The VM is stopped. Run ./lab.sh up first."; fi
  if ! web_up; then start_web; fi
  say "Switching the active lab to $(upper "$target") 2026 (reseeds the cluster)"
  local result
  result=$(curl "${CURL_OPTS[@]}" --max-time 900 -X POST "$URL/api/labs/$target/activate") || fail "Lab switch failed; inspect the web UI or .run/web.log"
  printf '%s' "$result" | /usr/bin/python3 -c 'import json,sys; d=json.load(sys.stdin); print("Active lab:", (d.get("lab") or "").upper() or "unchanged")'
  printf 'Open: %s/lab/%s\n' "$URL" "$target"
}

cmd_reset() {
  if [[ "$PLATFORM" == "openshift" ]]; then
    require_openshift
    URL="${URL:-$(oc_web_url)}"
    [[ -n "$URL" ]] || fail "The web Route is not available; run deploy/openshift/deploy.sh"
    local target="${1:-$(active_lab_id)}"
    [[ "$target" == "ckad" || "$target" == "ckadb" || "$target" == "cka" || "$target" == "ckab" || "$target" == "cks" || "$target" == "cksb" ]] || fail "Usage: ./lab.sh reset [ckad|ckadb|cka|ckab|cks|cksb]"
    if [[ "$target" != "$(active_lab_id)" ]]; then
      say "$target is not active; switching to it also reseeds the cluster"
      cmd_switch "$target"
      return
    fi
    if ! web_up; then start_web; fi
    say "Resetting the $(upper "$target") lab, /course, Docker state and exam timer"
    local result
    result=$(curl "${CURL_OPTS[@]}" --max-time 900 -X POST "$URL/api/labs/$target/reset") || \
      fail "Reset failed (see the web UI toast or: oc logs deployment/k8s-learning-lab-web -n $NAMESPACE)"
    printf '%s' "$result" | /usr/bin/python3 -c 'import json,sys; d=json.load(sys.stdin); print("Reset complete:", d.get("ok"))'
    return
  fi
  ensure_lima
  if ! vm_running; then fail "The VM is stopped. Run ./lab.sh up first."; fi
  if [[ "$PLATFORM" == "kvm" ]] && ! web_up; then start_web; fi
  local target="${1:-}"
  if [[ -z "$target" ]]; then
    if [[ -f "$STATE_DIR/active-lab.txt" ]]; then target=$(cat "$STATE_DIR/active-lab.txt"); else target=ckad; fi
  fi
  [[ "$target" == "ckad" || "$target" == "ckadb" || "$target" == "cka" || "$target" == "ckab" || "$target" == "cks" || "$target" == "cksb" ]] || fail "Usage: ./lab.sh reset [ckad|ckadb|cka|ckab|cks|cksb]"
  if [[ "$target" != "$(active_lab_id)" ]]; then
    say "$target is not active; switching to it also reseeds the cluster"
    cmd_switch "$target"
    return
  fi
  if web_up; then
    say "Resetting the $(upper "$target") lab, /course, Docker state and exam timer"
    local result
    result=$(curl "${CURL_OPTS[@]}" --max-time 900 -X POST "$URL/api/labs/$target/reset") || fail "Reset failed (see the web UI toast or .run/web.log)"
    printf '%s' "$result" | /usr/bin/python3 -c 'import json,sys; d=json.load(sys.stdin); print("Reset complete:", d.get("ok"))'
  else
    say "Resetting the $(upper "$target") lab (web UI not running)"
    local seed=/lab/setup/seed-lab.sh
    [[ "$target" == "cka" ]] && seed=/lab/setup/cka-seed.sh
    "$LIMACTL" shell "$VM_NAME" -- sudo bash "$seed" --reset
    rm -f "$STATE_DIR/exam.json"
  fi
}

cmd_check() {
  if [[ "$PLATFORM" == "openshift" ]]; then
    require_openshift
    URL="${URL:-$(oc_web_url)}"
    [[ -n "$URL" ]] || fail "The web Route is not available; run deploy/openshift/deploy.sh"
    local n="${1:-}" lab
    lab=$(active_lab_id)
    if [[ -z "$n" || "$n" == "all" ]]; then
      say "Checking all 17 scenarios"
      curl "${CURL_OPTS[@]}" --max-time 900 -X POST "$URL/api/labs/$lab/check-all" | \
        /usr/bin/python3 -c 'import json,sys; d=json.load(sys.stdin); print("%s/%s scenarios passing" % (d.get("passed", 0), d.get("total", 17))); [print("  Q%s: %s \u2014 %s" % (k, "PASS" if v.get("passed") else "fail", v.get("summary", ""))) for k, v in sorted(d.get("results", {}).items(), key=lambda x: int(x[0]))]'
    elif [[ "$n" =~ ^([1-9]|1[0-7])$ ]]; then
      curl "${CURL_OPTS[@]}" --max-time 180 -X POST "$URL/api/labs/$lab/check/$n" | /usr/bin/python3 -m json.tool
    else
      fail "Usage: ./lab.sh check [1-17|all]"
    fi
    return
  fi
  ensure_lima
  if ! vm_running; then fail "The VM is stopped. Run ./lab.sh up first."; fi
  if [[ "$PLATFORM" == "kvm" ]] && ! web_up; then start_web; fi
  local n="${1:-}"
  local validation_script=/lab/app/validators.py
  [[ "$(active_lab_id)" == "cka" ]] && validation_script=/lab/app/cka_validators.py
  [[ "$(active_lab_id)" == "cks" ]] && validation_script=/lab/app/cks_validators.py
  if [[ -z "$n" || "$n" == "all" ]]; then
    if web_up; then
      say "Checking all 17 scenarios"
      curl "${CURL_OPTS[@]}" --max-time 240 -X POST "$URL/api/check-all" | /usr/bin/python3 -c 'import json,sys; d=json.load(sys.stdin); print("%s/%s scenarios passing" % (d.get("passed", 0), d.get("total", 17))); [print("  Q%s: %s — %s" % (k, "PASS" if v.get("passed") else "fail", v.get("summary", ""))) for k, v in sorted(d.get("results", {}).items(), key=lambda x: int(x[0]))]'
    else
      for i in $(seq 1 17); do vm_exec /usr/bin/python3 "$validation_script" "$i" 2>/dev/null | /usr/bin/python3 -c 'import json,sys; d=json.load(sys.stdin); print(("PASS" if d.get("passed") else "fail"), d.get("summary",""))' | sed "s/^/Q$i: /"; done
    fi
  elif [[ "$n" =~ ^([1-9]|1[0-7])$ ]]; then
    vm_exec /usr/bin/python3 "$validation_script" "$n" | /usr/bin/python3 -m json.tool
  else
    fail "Usage: ./lab.sh check [1-17|all]"
  fi
}

cmd_image() {
  local action="${1:-status}"
  case "$action" in
    status|save|delete|autosave) "$KVM_PY" "$ROOT/tools/lab_image.py" "$action" ;;
    *) fail "Usage: ./lab.sh image [status|save|delete]" ;;
  esac
}

cmd_logs() {
  if [[ "$PLATFORM" == "openshift" ]]; then
    require_openshift
    oc logs deployment/k8s-learning-lab-web -n "$NAMESPACE" --tail=80
    return
  fi
  if web_up; then tail -n 80 "$RUN_DIR/web.log"; else fail "The web UI is not running"; fi
}

cmd_test() {
  ensure_venv
  if ! "$ROOT/.venv/bin/python" -c 'import pytest' >/dev/null 2>&1; then
    say "Installing test dependencies"
    "$ROOT/.venv/bin/pip" install --quiet -r "$ROOT/requirements-dev.txt"
  fi
  local mode="${1:-quick}"
  case "$mode" in
    quick) "$ROOT/.venv/bin/pytest" -q ;;
    unit) "$ROOT/.venv/bin/pytest" -q -m unit tests/unit ;;
    integration) "$ROOT/.venv/bin/pytest" -q -m integration tests/integration ;;
    e2e) RUN_E2E=1 "$ROOT/.venv/bin/pytest" -q tests/e2e/test_live_e2e.py ;;
    all) "$ROOT/.venv/bin/pytest" -q && RUN_E2E=1 "$ROOT/.venv/bin/pytest" -q tests/e2e/test_live_e2e.py ;;
    answer-keys) RUN_ANSWER_KEYS=1 "$ROOT/.venv/bin/pytest" -q tests/e2e/test_answer_keys_e2e.py ;;
    rebuild) RUN_E2E=1 RUN_REBUILD=1 "$ROOT/.venv/bin/pytest" -q tests/e2e/test_rebuild_e2e.py ;;
    ui-deploy) RUN_E2E=1 RUN_REBUILD=1 "$ROOT/.venv/bin/pytest" -q tests/e2e/test_ui_deploy_e2e.py ;;
    *) fail "Usage: ./lab.sh test [quick|unit|integration|e2e|all|answer-keys|rebuild|ui-deploy]" ;;
  esac
}

destroy_lima_environment() {
  cmd_down
  ensure_lima
  if vm_exists; then
    "$LIMACTL" delete -f "$VM_NAME"
    say "Deleted the Lima VM $VM_NAME"
  else
    say "No Lima VM exists"
  fi
  rm -f "$STATE_DIR/exam.json" "$STATE_DIR/active-lab.txt" "$RUN_DIR/web.pid"
  say "Cleared the launcher timer, scorecard state and active-lab marker"
}

confirm_destroy() {
  local action="$1" target="$2"
  if [[ "${ASSUME_YES:-0}" == "1" ]]; then return; fi
  [[ -t 0 ]] || fail "Confirmation required: re-run with --yes (destroys all state in the lab VM)."
  printf '\nThis will DESTROY the lab VM %s (all labs, cluster data, progress and timer).\n' "$VM_NAME"
  printf 'It will then %s. Source files, manifests and logs on the host are kept.\n' "$action"
  printf 'Type %s to continue: ' "$target"
  local answer
  read -r answer
  [[ "$answer" == "$target" ]] || fail "Cancelled."
}

cmd_destroy() {
  local -a rest=()
  ASSUME_YES=0
  local arg
  for arg in "$@"; do
    case "$arg" in
      --yes|-y) ASSUME_YES=1 ;;
      *) rest+=("$arg") ;;
    esac
  done
  (( ${#rest[@]} == 0 )) || fail "Usage: ./lab.sh destroy [--yes]"
  confirm_destroy "leave no lab VM behind" "DESTROY"
  if [[ "$PLATFORM" == "openshift" ]]; then
    require_openshift
    URL="${URL:-$(oc_web_url)}"
    local lab
    lab=$(active_lab_id)
    if [[ -n "$URL" ]] && web_up; then
      curl "${CURL_OPTS[@]}" --max-time 600 -X POST "$URL/api/labs/$lab/destroy" >/dev/null || fail "Destroy failed"
    else
      oc delete vm "$VM_NAME" -n "$NAMESPACE" --ignore-not-found
      oc delete secret "$VM_NAME-cloudinit" -n "$NAMESPACE" --ignore-not-found
    fi
    say "Deleted the KubeVirt VM. The web UI and VM template remain deployed."
    return
  fi
  if [[ "$PLATFORM" == "kvm" ]]; then
    ensure_kvm_tools
    local lab
    lab=$(active_lab_id)
    if web_up; then
      curl "${CURL_OPTS[@]}" --max-time 600 -X POST "$URL/api/labs/$lab/destroy" >/dev/null || fail "Destroy failed; inspect $RUN_DIR/web.log"
    else
      kvm_ctl delete || fail "Could not delete the KVM VM"
      rm -f "$STATE_DIR/exam.json" "$STATE_DIR/setup.json" "$STATE_DIR/active-lab.txt"
    fi
    stop_desktop_tunnel
    say "Deleted the KVM VM. Rebuild it with: ./lab.sh recreate <ckad|ckadb|cka|ckab|cks|cksb>"
    return
  fi
  destroy_lima_environment
  say "Lab environment destroyed. Rebuild one from IaC with: ./lab.sh recreate <ckad|ckadb|cka|ckab|cks|cksb>"
}

cmd_recreate() {
  local -a rest=()
  ASSUME_YES=0
  FRESH=0
  local arg
  for arg in "$@"; do
    case "$arg" in
      --yes|-y) ASSUME_YES=1 ;;
      --fresh|--from-scratch) FRESH=1 ;;
      *) rest+=("$arg") ;;
    esac
  done
  (( ${#rest[@]} <= 1 )) || fail "Usage: ./lab.sh recreate <ckad|ckadb|cka|ckab|cks|cksb> [--yes] [--fresh]"
  local target="${rest[0]:-$(active_lab_id)}"
  [[ "$target" == "ckad" || "$target" == "ckadb" || "$target" == "cka" || "$target" == "ckab" || "$target" == "cks" || "$target" == "cksb" ]] || \
    fail "Usage: ./lab.sh recreate <ckad|ckadb|cka|ckab|cks|cksb> [--yes] [--fresh]"
  if [[ "$FRESH" == "1" ]]; then
    say "Discarding the golden image so this rebuild provisions from scratch"
    "$KVM_PY" "$ROOT/tools/lab_image.py" delete >/dev/null 2>&1 || true
  fi
  if [[ "$PLATFORM" == "openshift" ]]; then
    local lab
    lab=$(active_lab_id)
    confirm_destroy "recreate the KubeVirt VM from the OpenShift Template and reseed $(upper "$target") 2026" "$target"
    require_openshift
    URL="${URL:-$(oc_web_url)}"
    [[ -n "$URL" ]] || fail "The web Route is not available; run deploy/openshift/deploy.sh"
    if ! web_up; then start_web; fi
    say "Deleting the current KubeVirt VM"
    curl "${CURL_OPTS[@]}" --max-time 600 -X POST "$URL/api/labs/$lab/destroy" >/dev/null || fail "Destroy failed"
    say "Deploying $(upper "$target") 2026 from the KubeVirt VM template"
    curl "${CURL_OPTS[@]}" --max-time 2400 -X POST "$URL/api/labs/$target/activate" >/dev/null || fail "Rebuild failed"
    say "Recreated $(upper "$target") 2026 from scratch — open $URL"
    return
  fi
  if [[ "$PLATFORM" == "kvm" ]]; then
    ensure_venv
    "$ROOT/.venv/bin/python" "$ROOT/tools/lab_iac.py" validate "$target" >/dev/null || \
      fail "IaC manifest validation failed for $target"
    local lab
    lab=$(active_lab_id)
    confirm_destroy "recreate the KVM VM from the Ubuntu cloud image and reseed $(upper "$target") 2026" "$target"
    if ! web_up; then start_web; fi
    say "Deleting the current KVM VM"
    curl "${CURL_OPTS[@]}" --max-time 600 -X POST "$URL/api/labs/$lab/destroy" >/dev/null || fail "Destroy failed"
    say "Deploying $(upper "$target") 2026 from a fresh KVM VM"
    curl "${CURL_OPTS[@]}" --max-time 2400 -X POST "$URL/api/labs/$target/activate" >/dev/null || fail "Rebuild failed"
    say "Recreated $(upper "$target") 2026 from scratch — open $URL"
    return
  fi
  ensure_venv
  "$ROOT/.venv/bin/python" "$ROOT/tools/lab_iac.py" validate "$target" >/dev/null || \
    fail "IaC manifest validation failed for $target"
  confirm_destroy "rebuild the VM from infra/labs/$target.yaml and provision Kubernetes ${K8S_VERSION:-v1.37.4} for $(upper "$target") 2026" "$target"
  destroy_lima_environment
  say "Deploying $(upper "$target") 2026 from infra/labs/$target.yaml"
  cmd_up
  if [[ "$target" == "ckad" ]]; then
    printf '%s\n' "$target" > "$STATE_DIR/active-lab.txt"
  else
    cmd_switch "$target"
  fi
  say "Recreated $(upper "$target") 2026 from scratch — open $URL"
}

cmd_ssh() {
  if [[ "$PLATFORM" == "openshift" ]]; then
    require_openshift
    local pod
    pod=$(oc_web_pod)
    [[ -n "$pod" ]] || fail "The web pod is not running; run ./lab.sh up first."
    local ssh_host="${VM_NAME}-ssh.${NAMESPACE}.svc"
    if (( $# > 0 )); then
      oc exec -n "$NAMESPACE" "$pod" -c web -- \
        ssh -i /etc/k8s-learning-lab/ssh/id_ed25519 -o BatchMode=yes -o StrictHostKeyChecking=no \
        -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR "candidate@$ssh_host" "bash -lc $(printf '%q' "$*")"
    else
      exec oc exec -it -n "$NAMESPACE" "$pod" -c web -- \
        ssh -tt -i /etc/k8s-learning-lab/ssh/id_ed25519 -o StrictHostKeyChecking=no \
        -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR "candidate@$ssh_host" bash -l
    fi
    return
  fi
  if [[ "$PLATFORM" == "kvm" ]]; then
    ensure_kvm_tools
    if ! vm_running; then fail "The VM is stopped. Run ./lab.sh up first."; fi
    if (( $# > 0 )); then
      kvm_ctl ssh -- bash -lc "$*"
    else
      exec "$KVM_PY" "$ROOT/tools/kvm_vm.py" ssh
    fi
    return
  fi
  ensure_lima
  if ! vm_running; then fail "The VM is stopped. Run ./lab.sh up first."; fi
  if (( $# > 0 )); then "$LIMACTL" shell "$VM_NAME" -- bash -lc "$*"; else exec "$LIMACTL" shell "$VM_NAME" -- bash -l; fi
}

cmd_help() {
  cat <<EOF
K8s Learning Labs — CKAD A/B + CKA A/B + CKS A/B · local Kubernetes 1.37.4

Usage: ./lab.sh <command> [args]

  up             Create/start the lab VM and the web UI (idempotent)
  down           Stop the web UI and the VM (disk and progress are kept)
  status         Show VM, Kubernetes, active lab and web UI status
  url            Print the web UI URL
  open           Open the web UI in the default browser
  ssh [command]  Open a shell in the VM, or run one command there
  switch <lab>   Reseed and activate ckad, ckadb, cka, ckab, cks or cksb
  reset [lab]    Delete and reseed the active lab; reset the timer
  recreate <lab> Destroy and rebuild the VM (reuses the golden image; add --fresh to reprovision)
  image [action] Show/save/delete the provisioned golden image (status|save|delete)
  destroy        Destroy the VM, active lab, score and timer (destructive)
  test [layer]   Run pytest: quick (default), unit, integration, e2e, all, answer-keys, rebuild, ui-deploy
  check [n|all]  Run one validator (1-17) or every validator
  logs           Show the last 80 lines of the web server log
  web <action>   Control only the web UI: start, stop, restart, status, logs
  help           Show this help

Platform: $PLATFORM ($(uname -s)). Supported platforms: lima (macOS), kvm (Linux
desktop libvirt/QEMU with the 'default' storage pool and network) and openshift
(KubeVirt VirtualMachine behind an OpenShift Route). On Linux lab.sh uses
OpenShift when its Route is visible to oc and the local KVM VM otherwise; set
K8S_LAB_PLATFORM=lima|kvm|openshift to force one.
Web UI: $URL
EOF
}

main() {
  local command="${1:-help}"
  shift || true
  case "$command" in
    up|start) cmd_up "$@" ;;
    down|stop) cmd_down "$@" ;;
    status) cmd_status "$@" ;;
    url) printf '%s\n' "$URL" ;;
    open) open "$URL" ;;
    reset) cmd_reset "$@" ;;
    destroy) cmd_destroy "$@" ;;
    recreate) cmd_recreate "$@" ;;
    switch|use|lab) cmd_switch "$@" ;;
    check) cmd_check "$@" ;;
    logs) cmd_logs "$@" ;;
    image|golden|snapshot) cmd_image "$@" ;;
    test|tests) cmd_test "$@" ;;
    web|ui|webui) cmd_web "$@" ;;
    ssh|shell) cmd_ssh "$@" ;;
    help|-h|--help) cmd_help ;;
    *) cmd_help; exit 1 ;;
  esac
}

main "$@"
