#!/usr/bin/env bash
# Start/stop only the K8s Learning Labs web UI (does not touch the Lima VM).
# Usage: ./webui.sh start|stop|restart|status|logs
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$ROOT/lab.sh" web "$@"
