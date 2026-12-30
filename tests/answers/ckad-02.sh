#!/usr/bin/env bash
# Reference answer: CKAD 02 — Fix the inventory CronJob
set -Eeuo pipefail

kubectl patch cronjob inventory-sync -n ckad-jobs --type=merge -p '{"spec":{"schedule":"*/15 * * * *","concurrencyPolicy":"Forbid","successfulJobsHistoryLimit":2,"failedJobsHistoryLimit":1}}'
