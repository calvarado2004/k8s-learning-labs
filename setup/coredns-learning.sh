#!/usr/bin/env bash
# Pin CoreDNS to the control-plane node (avoids worker DNS loops) and add a
# stable cluster-DNS record for the local registry.
set -Eeuo pipefail
export KUBECONFIG=/etc/kubernetes/admin.conf
NODE_IP="${NODE_IP:-$(ip route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="src"){print $(i+1); exit}}')}"
kubectl -n kube-system patch deployment coredns --type=merge \
  -p '{"spec":{"template":{"spec":{"nodeSelector":{"kubernetes.io/hostname":"labs-control"}}}}}' >/dev/null
python3 - "$NODE_IP" <<'PY'
import json, subprocess, sys
node_ip = sys.argv[1]
cm = json.loads(subprocess.check_output(["kubectl", "-n", "kube-system", "get", "configmap", "coredns", "-o", "json"], text=True))
core = cm["data"]["Corefile"]
import re
if "registry.labs.local" in core:
    core = re.sub(r"\d+\.\d+\.\d+\.\d+ registry\.labs\.local", f"{node_ip} registry.labs.local", core)
else:
    block = "    hosts {\n        %s registry.labs.local\n        fallthrough\n    }\n" % node_ip
    if ".:53 {\n" not in core:
        raise SystemExit("unexpected CoreDNS Corefile")
    core = core.replace(".:53 {\n", ".:53 {\n" + block, 1)
patch = json.dumps({"data": {"Corefile": core}})
subprocess.run(["kubectl", "-n", "kube-system", "patch", "configmap", "coredns", "--type=merge", "-p", patch], check=True)
PY
kubectl -n kube-system rollout restart deployment/coredns >/dev/null
kubectl -n kube-system rollout status deployment/coredns --timeout=240s >/dev/null
printf 'CoreDNS pinned to labs-control and registry.labs.local -> %s\n' "$NODE_IP"
