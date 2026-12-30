#!/bin/sh
# Docker 29.10.2 (iptables-nft backend) does not install a default-bridge
# ICC drop rule for daemon.json's "icc": false. Mirror the documented
# behaviour in DOCKER-USER when the Docker service starts.
ICC=$(/usr/bin/python3 - <<'PY'
import json
try:
    d=json.load(open('/etc/docker/daemon.json'))
    print('false' if d.get('icc') is False else 'other')
except Exception:
    print('other')
PY
)
IPT=/usr/sbin/iptables
i=0
while ! "$IPT" -S DOCKER-USER >/dev/null 2>&1; do
  i=$((i+1)); [ "$i" -ge 30 ] && exit 0; sleep 0.2
done
while "$IPT" -C DOCKER-USER -i docker0 -o docker0 -j DROP >/dev/null 2>&1; do
  "$IPT" -D DOCKER-USER -i docker0 -o docker0 -j DROP >/dev/null 2>&1 || true
done
if [ "$ICC" = false ]; then
  "$IPT" -I DOCKER-USER 1 -i docker0 -o docker0 -j DROP >/dev/null 2>&1 || true
fi
exit 0
