#!/usr/bin/env bash
# Seed/reset the CKA B 17. Must run as root.
set -Eeuo pipefail
exec /usr/bin/python3 /lab/setup/seed_ckab.py --reset
