#!/usr/bin/env bash
# Deploy K8s Learning Labs on OpenShift (web UI + KubeVirt VM template).
#
# Usage:
#   deploy/openshift/deploy.sh                 apply manifests, build the web image, wait for rollout
#   deploy/openshift/deploy.sh --skip-build    apply manifests only (image must already exist)
#   deploy/openshift/deploy.sh --activate ckad start the lab VM through the web API (long first boot)
#
# Environment: K8S_LAB_NAMESPACE (default k8s-learning-labs)
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
NS="${K8S_LAB_NAMESPACE:-k8s-learning-labs}"
DIR="$ROOT/deploy/openshift"
BUILD=1
ACTIVATE=""

say() { printf '\033[1;36m[k8s-learning-lab]\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31m[k8s-learning-lab]\033[0m %s\n' "$*" >&2; exit 1; }

while (( $# > 0 )); do
  case "$1" in
    --skip-build) BUILD=0; shift ;;
    --activate) ACTIVATE="${2:-ckad}"; shift 2 ;;
    --activate=*) ACTIVATE="${1#*=}"; shift ;;
    -h|--help) sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) fail "Unknown argument: $1" ;;
  esac
done

command -v oc >/dev/null 2>&1 || fail "The OpenShift CLI (oc) is required."
command -v ssh-keygen >/dev/null 2>&1 || fail "ssh-keygen is required."
oc whoami >/dev/null 2>&1 || fail "Not logged in to an OpenShift cluster (run oc login)."

# ---------------------------------------------------------------- namespace
if ! oc get namespace "$NS" >/dev/null 2>&1; then
  say "Creating project $NS"
  oc new-project "$NS" --display-name="K8s Learning Labs" >/dev/null
else
  say "Using project $NS"
  oc project "$NS" >/dev/null
fi

# --------------------------------------------------------------- SSH keypair
if ! oc get secret k8s-learning-lab-ssh -n "$NS" >/dev/null 2>&1; then
  say "Generating the lab SSH keypair (stored in Secret k8s-learning-lab-ssh)"
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  ssh-keygen -q -t ed25519 -N '' -C k8s-learning-lab -f "$tmp/id_ed25519"
  oc create secret generic k8s-learning-lab-ssh -n "$NS" \
    --from-file=id_ed25519="$tmp/id_ed25519" \
    --from-file=id_ed25519.pub="$tmp/id_ed25519.pub" >/dev/null
fi

# --------------------------------------------------------------- manifests
say "Applying RBAC, storage, build, service, route and the KubeVirt Template"
oc apply -n "$NS" -f "$DIR/rbac.yaml" >/dev/null
oc apply -n "$NS" -f "$DIR/storage.yaml" >/dev/null
oc apply -n "$NS" -f "$DIR/buildconfig.yaml" >/dev/null
oc apply -n "$NS" -f "$DIR/kubevirt-template.yaml" >/dev/null
oc apply -n "$NS" -f "$DIR/service.yaml" >/dev/null
oc apply -n "$NS" -f "$DIR/deployment.yaml" >/dev/null
oc apply -n "$NS" -f "$DIR/routes.yaml" >/dev/null

# ------------------------------------------------------------------ build
if [[ "$BUILD" == "1" ]]; then
  say "Building the web image with OpenShift BuildConfig (oc start-build --from-dir)"
  oc start-build k8s-learning-lab-web -n "$NS" --from-dir "$ROOT" --follow
  say "Restarting the web Deployment so it pulls the freshly built image"
  oc rollout restart deployment/k8s-learning-lab-web -n "$NS" >/dev/null || true
else
  say "Skipping the image build (--skip-build)"
fi

say "Waiting for the web Deployment to roll out"
oc rollout status deployment/k8s-learning-lab-web -n "$NS" --timeout=600s

WEB="https://$(oc get route k8s-learning-lab -n "$NS" -o jsonpath='{.spec.host}')"
NOVNC="https://$(oc get route k8s-learning-lab-novnc -n "$NS" -o jsonpath='{.spec.host}')"

# --------------------------------------------------------------- optional activate
if [[ -n "$ACTIVATE" ]]; then
  say "Activating $ACTIVATE through the web API (first boot provisions Kubernetes, ~15-25 min)"
  curl -kfsS --max-time 2400 -X POST "$WEB/api/labs/$ACTIVATE/activate" >/dev/null || \
    fail "Activation failed - check: oc logs deployment/k8s-learning-lab-web -n $NS"
fi

printf '\n  K8s Learning Labs is deployed on OpenShift\n'
printf '  Web UI:      %s\n' "$WEB"
printf '  noVNC:       %s/vnc.html\n' "$NOVNC"
printf '  VM template: oc process k8s-learning-lab-vm -n %s -p SSH_PUBKEY="$(oc get secret k8s-learning-lab-ssh -n %s -o jsonpath='{.data.id_ed25519\.pub}' | base64 -d)" | oc apply -n %s -f -\n' "$NS" "$NS" "$NS"
printf '  Start VM:    oc patch vm k8s-learning-lab -n %s --type merge -p '"'"'{"spec":{"runStrategy":"Always"}}'"'"'\n' "$NS"
printf '  Or use virtctl: virtctl start k8s-learning-lab -n %s\n\n' "$NS"
