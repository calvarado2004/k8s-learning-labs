#!/usr/bin/env bash
# Reference answer: CKAD 11 — Find the retry code in the logs
set -Eeuo pipefail

kubectl logs batch-reader -n ckad-observe | grep WARN
kubectl logs batch-reader -n ckad-observe | sed -n 's/.*code=\([^ ]*\).*/\1/p' | tr -d '\n' > /course/ckad/11/code.txt
