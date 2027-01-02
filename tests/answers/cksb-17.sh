#!/usr/bin/env bash
# Reference answer: CKSB 17 — Find the Secret read by a service account in the audit log
set -Eeuo pipefail

sudo python3 - <<'PY'
import glob, json, os

name = None
files = sorted(glob.glob('/etc/kubernetes/audit/logs/audit*.log'),
               key=lambda p: os.path.getmtime(p), reverse=True)
for path in files:
    try:
        lines = open(path, errors='ignore')
    except OSError:
        continue
    for line in lines:
        try:
            event = json.loads(line)
        except Exception:
            continue
        if (event.get('user') or {}).get('username') != 'system:serviceaccount:cksb-audit:night-operator':
            continue
        ref = event.get('objectRef') or {}
        if event.get('verb') == 'get' and ref.get('resource') == 'secrets' \
                and ref.get('namespace') == 'cksb-audit' and ref.get('name'):
            name = ref['name']
            break
    if name:
        break
out = '/opt/course/cksb/17/secret.txt'
open(out, 'w').write((name or '') + '\n')
print(name)
PY
