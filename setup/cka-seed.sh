#!/usr/bin/env bash
# Seed/reset the original CKA 17. Must run as root.
set -Eeuo pipefail
exec /usr/bin/python3 /lab/setup/seed_cka.py --reset
