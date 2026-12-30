# Web UI image for OpenShift. Build with the repo root as context:
#   oc start-build k8s-learning-lab-web --from-dir=. --follow
# or let the Git BuildConfig in buildconfig.yaml build it from this branch.
FROM python:3.12-slim-bookworm

ARG VIRTCTL_VERSION=v1.4.1

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl openssh-client \
 && rm -rf /var/lib/apt/lists/*

# virtctl talks to KubeVirt with the pod's service-account token.
RUN set -eux; \
    arch="$(dpkg --print-architecture)"; \
    curl -fsSL -o /usr/local/bin/virtctl \
      "https://github.com/kubevirt/kubevirt/releases/download/${VIRTCTL_VERSION}/virtctl-${VIRTCTL_VERSION}-linux-${arch}"; \
    chmod 0755 /usr/local/bin/virtctl

WORKDIR /opt/k8s-learning-labs

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY data ./data
COPY deploy/openshift/kubevirt-template.yaml ./deploy/openshift/kubevirt-template.yaml

# OpenShift runs images with an arbitrary UID in group 0.
RUN chgrp -R 0 /opt/k8s-learning-labs \
 && chmod -R g=u /opt/k8s-learning-labs \
 && mkdir -p /opt/k8s-learning-labs/.state /opt/k8s-learning-labs/.run \
 && chmod -R g+w /opt/k8s-learning-labs/.state /opt/k8s-learning-labs/.run

EXPOSE 8000
USER 1001:0

CMD ["uvicorn", "app.server:app", "--host", "0.0.0.0", "--port", "8000"]
