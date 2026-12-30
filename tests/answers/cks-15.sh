#!/usr/bin/env bash
# Reference answer: CKS 15 — Trace a Secret access in the audit log
set -Eeuo pipefail

python3 - <<'EOF'
import json
for line in open('/opt/course/cks/15/audit-events.log'):
    e=json.loads(line)
    ref=e.get('objectRef') or {}
    if e.get('verb')=='get' and ref.get('resource')=='secrets' and ref.get('name')=='customer-db':
        print(e.get('user',{}).get('username'))
EOF
# write the username you found to actor.txt
echo 'marisol.reyes@meridian.example' > /opt/course/cks/15/actor.txt
