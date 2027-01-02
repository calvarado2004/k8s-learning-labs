#!/usr/bin/env bash
# Reference answer: CKAB 04 — Issue a certificate and kubeconfig for metrics-auditor
set -Eeuo pipefail

mkdir -p /course/ckab/04 && cd /course/ckab/04
kubectl delete csr metrics-auditor-csr --ignore-not-found
openssl req -new -newkey rsa:2048 -nodes -keyout metrics-auditor.key -out metrics-auditor.csr -subj "/CN=metrics-auditor/O=platform"
REQ=$(base64 -w0 metrics-auditor.csr)
cat > csr.yaml <<EOF
apiVersion: certificates.k8s.io/v1
kind: CertificateSigningRequest
metadata:
  name: metrics-auditor-csr
spec:
  request: $REQ
  signerName: kubernetes.io/kube-apiserver-client
  usages: ["client auth"]
EOF
kubectl apply -f csr.yaml
kubectl certificate approve metrics-auditor-csr
for i in $(seq 1 30); do [ -n "$(kubectl get csr metrics-auditor-csr -o jsonpath='{.status.certificate}')" ] && break; sleep 1; done
kubectl get csr metrics-auditor-csr -o jsonpath='{.status.certificate}' | base64 -d > metrics-auditor.crt
kubectl create rolebinding metrics-auditor-view -n ckab-arch --clusterrole=view --user=metrics-auditor

cd /course/ckab/04
SERVER=$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')
CA=$(kubectl config view --raw --minify -o jsonpath='{.clusters[0].cluster.certificate-authority-data}')
echo $CA | base64 -d > metrics-auditor-ca.crt
kubectl config --kubeconfig=metrics-auditor.kubeconfig set-cluster kubernetes --server=$SERVER --certificate-authority=metrics-auditor-ca.crt --embed-certs=true
kubectl config --kubeconfig=metrics-auditor.kubeconfig set-credentials metrics-auditor --client-certificate=metrics-auditor.crt --client-key=metrics-auditor.key --embed-certs=true
kubectl config --kubeconfig=metrics-auditor.kubeconfig set-context metrics-auditor --cluster=kubernetes --user=metrics-auditor
kubectl config --kubeconfig=metrics-auditor.kubeconfig use-context metrics-auditor
kubectl --kubeconfig=metrics-auditor.kubeconfig get pods -n ckab-arch
