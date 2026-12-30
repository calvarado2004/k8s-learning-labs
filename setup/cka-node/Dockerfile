FROM ubuntu:24.04

ARG KUBEADM_VERSION=1.37.4-1.1
ARG KUBELET_VERSION=1.37.4-1.1
ARG KUBECTL_VERSION=1.37.4-1.1
ARG SSH_PUBKEY

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl gnupg lsb-release \
      systemd systemd-sysv dbus openssh-server sudo \
      iproute2 iptables conntrack socat ethtool net-tools iputils-ping \
      procps kmod jq vim-tiny less mount util-linux \
 && rm -rf /var/lib/apt/lists/*

# Kubernetes packages: keep both the 1.36 and 1.37 repositories configured.
# The candidate worker is installed with kubeadm 1.37 but kubelet/kubectl 1.36,
# so the learner performs the update themselves.
RUN install -m 0755 -d /etc/apt/keyrings \
 && curl -fsSL --retry 8 --retry-delay 5 --retry-all-errors --connect-timeout 20 https://pkgs.k8s.io/core:/stable:/v1.37/deb/Release.key \
      | gpg --dearmor --yes -o /etc/apt/keyrings/kubernetes-apt-keyring.gpg \
 && printf '%s\n' \
      'deb [signed-by=/etc/apt/keyrings/kubernetes-apt-keyring.gpg] https://pkgs.k8s.io/core:/stable:/v1.37/deb/ /' \
      > /etc/apt/sources.list.d/kubernetes-v137.list \
 && printf '%s\n' \
      'deb [signed-by=/etc/apt/keyrings/kubernetes-apt-keyring.gpg] https://pkgs.k8s.io/core:/stable:/v1.36/deb/ /' \
      > /etc/apt/sources.list.d/kubernetes-v136.list \
 && curl -fsSL --retry 8 --retry-delay 5 --retry-all-errors --connect-timeout 20 https://download.docker.com/linux/ubuntu/gpg \
      | gpg --dearmor --yes -o /etc/apt/keyrings/docker.gpg \
 && printf '%s\n' \
      "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu noble stable" \
      > /etc/apt/sources.list.d/docker.list \
 && chmod a+r /etc/apt/keyrings/*.gpg

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      kubeadm=${KUBEADM_VERSION} kubelet=${KUBELET_VERSION} kubectl=${KUBECTL_VERSION} \
      kubernetes-cni cri-tools containerd.io \
 && rm -rf /var/lib/apt/lists/*

# The kubeadm cluster uses the systemd cgroup driver. Mirror that here.
RUN mkdir -p /etc/containerd \
 && containerd config default > /etc/containerd/config.toml \
 && sed -i 's/SystemdCgroup = false/SystemdCgroup = true/g' /etc/containerd/config.toml \
 && sed -i -E "s#^([[:space:]]*sandbox[[:space:]]*=[[:space:]]*).*#\\1'registry.k8s.io/pause:3.10.2'#" /etc/containerd/config.toml \
 && printf '%s\n' \
      'runtime-endpoint: unix:///run/containerd/containerd.sock' \
      'image-endpoint: unix:///run/containerd/containerd.sock' \
      'timeout: 10' > /etc/crictl.yaml \
 && mkdir -p /etc/cni/net.d /Volumes/Data \
 && chmod 777 /Volumes/Data

# sshd and the candidate account. The public key is supplied by the host build.
RUN mkdir -p /run/sshd \
 && ssh-keygen -A \
 && cat > /etc/ssh/sshd_config.d/60-cka.conf <<'EOF'
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
PermitRootLogin no
UsePAM yes
PrintMotd no
EOF
RUN useradd -m -s /bin/bash candidate \
 && printf 'candidate ALL=(ALL) NOPASSWD:ALL\n' > /etc/sudoers.d/candidate \
 && chmod 440 /etc/sudoers.d/candidate \
 && install -d -o candidate -g candidate -m 700 /home/candidate/.ssh \
 && test -n "$SSH_PUBKEY" \
 && printf '%s\n' "$SSH_PUBKEY" > /home/candidate/.ssh/authorized_keys \
 && chown candidate:candidate /home/candidate/.ssh/authorized_keys \
 && chmod 600 /home/candidate/.ssh/authorized_keys

COPY container-mount-propagation.service /etc/systemd/system/container-mount-propagation.service
RUN systemctl enable containerd kubelet ssh container-mount-propagation.service

STOPSIGNAL SIGRTMIN+3
CMD ["/sbin/init"]
