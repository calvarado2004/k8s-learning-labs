#!/usr/bin/env bash
# Reference answer: CKADB 10 — Replace the retired CronJob API
set -Eeuo pipefail

sed -i 's#apiVersion: batch/v1beta1#apiVersion: batch/v1#' /course/ckadb/10/cronjob.yaml
kubectl apply -f /course/ckadb/10/cronjob.yaml
