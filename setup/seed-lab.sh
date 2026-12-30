#!/usr/bin/env bash
# Seed/reset the original CKAD 17. Must run as root.
set -Eeuo pipefail
exec /usr/bin/python3 /lab/setup/seed_ckad.py --reset
