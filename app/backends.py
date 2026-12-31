"""VM backends for K8s Learning Labs.

The web UI talks to its lab VM through one small interface so the same
FastAPI app can run in three places:

``lima``
    The original macOS + Lima workstation flow (``limactl shell`` / a local
    OpenSSH tunnel to noVNC).

``kvm``
    A Linux desktop KVM guest managed with libvirt (``qemu:///system``): an
    Ubuntu cloud image with a NoCloud seed ISO, a libvirt storage-pool disk
    and the ``default`` NAT network, reached over SSH plus a localhost tunnel.

``openshift``
    OpenShift Virtualization (KubeVirt).  The lab VM is a ``VirtualMachine``
    object, started/stopped with ``virtctl``, reached over a Kubernetes
    ``Service`` and exposed to browsers with OpenShift ``Route`` objects.

Environment variables
---------------------
K8S_LAB_PLATFORM       ``lima``, ``kvm`` or ``openshift`` (default: auto-detected)
K8S_LAB_LIBVIRT_URI    libvirt connection URI for ``kvm`` (default qemu:///system)
K8S_LAB_KVM_POOL       libvirt storage pool for the VM disks (default ``default``)
K8S_LAB_KVM_NETWORK    libvirt network for the VM NIC (default ``default``)
K8S_LAB_KVM_IMAGE      Ubuntu cloud image URL for ``kvm``
K8S_LAB_KVM_DIR        host state dir: SSH key, cloud-init, domain XML
K8S_LAB_VM             VirtualMachine name (default ``k8s-learning-lab``)
K8S_LAB_NAMESPACE      namespace of the VM (default: pod namespace)
K8S_LAB_SSH_HOST       host used for SSH (default ``<vm>-ssh.<ns>.svc``)
K8S_LAB_SSH_KEY        path to the OpenSSH private key
K8S_LAB_REPO_URL       repository cloned inside the VM on first boot
K8S_LAB_REPO_BRANCH    branch cloned inside the VM
K8S_LAB_NOVNC_URL      override for the noVNC page URL
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent
VM_NAME = os.environ.get("K8S_LAB_VM", "k8s-learning-lab")
LIMACTL = ROOT / ".tools" / "bin" / "limactl"
SERVICE_ACCOUNT_DIR = Path("/var/run/secrets/kubernetes.io/serviceaccount")
SETUP_FILE = ROOT / ".state" / "setup.json"
RUN_DIR = ROOT / ".run"

DEFAULT_REPO_URL = "https://github.com/calvarado2004/k8s-learning-labs.git"
DEFAULT_REPO_BRANCH = "linux-desktop"
DEFAULT_NOVNC_QUERY = "vnc.html?autoconnect=true&resize=remote&reconnect=true"


class BackendError(RuntimeError):
    """A VM operation failed in a way worth surfacing to the web UI."""


class BackendTimeout(BackendError):
    """A VM operation did not finish within its deadline."""


def platform_name() -> str:
    value = os.environ.get("K8S_LAB_PLATFORM", "").strip().lower()
    if value:
        return "openshift" if value == "kubevirt" else value
    # Inside an OpenShift pod the service environment is always present.
    if os.environ.get("KUBERNETES_SERVICE_HOST"):
        return "openshift"
    return "lima" if sys.platform == "darwin" else "kvm"


def make_backend(name: Optional[str] = None):
    name = (name or platform_name()).strip().lower()
    if name == "lima":
        return LimaBackend()
    if name in ("kvm", "libvirt", "qemu", "linux"):
        return KvmBackend()
    if name in ("openshift", "kubevirt"):
        return KubeVirtBackend()
    raise BackendError(f"Unknown K8S_LAB_PLATFORM {name!r} (use lima, kvm or openshift)")


def write_setup(state: str, step: int, total: int, title: str, detail: str) -> None:
    """Write .state/setup.json using the same shape as lab.sh."""
    try:
        SETUP_FILE.parent.mkdir(parents=True, exist_ok=True)
        now = int(time.time() * 1000)
        try:
            previous = json.loads(SETUP_FILE.read_text())
        except Exception:
            previous = {}
        started = previous.get("startedAt", now) if previous.get("state") in ("starting", "provisioning") else now
        payload = {
            "state": state, "step": int(step), "total": int(total),
            "title": title, "detail": detail, "startedAt": started, "updatedAt": now,
        }
        tmp = SETUP_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload) + "\n")
        tmp.replace(SETUP_FILE)
    except OSError:
        pass


def clear_setup() -> None:
    try:
        SETUP_FILE.unlink()
    except OSError:
        pass


# --------------------------------------------------------------------------- Lima


def limactl_binary() -> str:
    if LIMACTL.exists():
        return str(LIMACTL)
    found = shutil.which("limactl")
    if not found:
        raise BackendError("limactl not found; run ./lab.sh up")
    return found


class LimaBackend:
    """The original macOS/Lima lab VM (unchanged behaviour)."""

    name = "lima"

    def __init__(self) -> None:
        self.vm_name = VM_NAME

    # -- discovery ---------------------------------------------------------
    def exists(self) -> bool:
        return (Path.home() / ".lima" / self.vm_name / "lima.yaml").exists()

    def state(self) -> str:
        if not self.exists():
            return "absent"
        try:
            proc = subprocess.run(
                [limactl_binary(), "list", self.vm_name, "--json"],
                text=True, capture_output=True, timeout=20,
            )
            if proc.returncode != 0:
                return "unknown"
            raw = proc.stdout.strip()
            if not raw:
                return "unknown"
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                data = json.loads(raw.splitlines()[-1])
            if isinstance(data, list):
                data = next((item for item in data if item.get("name") == self.vm_name), {})
            return str(data.get("status") or data.get("state") or "unknown").lower()
        except Exception:
            return "unknown"

    # -- guest access ------------------------------------------------------
    def run(self, args: list[str], timeout: int = 60, sudo: bool = False) -> subprocess.CompletedProcess:
        command = [limactl_binary(), "shell", self.vm_name, "--"]
        if sudo:
            command += ["sudo", "-n"]
        command += args
        env = os.environ.copy()
        env.setdefault("LANG", "en_US.UTF-8")
        return subprocess.run(command, text=True, capture_output=True, timeout=timeout, env=env)

    def terminal_command(self) -> list[str]:
        """A dedicated SSH connection per terminal, avoiding shared ControlMaster."""
        ssh = shutil.which("ssh")
        ssh_config = Path.home() / ".lima" / self.vm_name / "ssh.config"
        if ssh and ssh_config.exists():
            return [
                ssh, "-F", str(ssh_config),
                "-o", "ControlMaster=no", "-o", "ControlPath=none",
                "-o", "ControlPersist=no", "-o", "LogLevel=ERROR", "-tt",
                f"lima-{self.vm_name}", "bash", "-l",
            ]
        return [limactl_binary(), "shell", self.vm_name, "--", "bash", "-l"]

    # -- lifecycle ---------------------------------------------------------
    def ensure_running(self, timeout: int = 1800) -> None:
        """Run ``lab.sh up``: create/boot Lima, provision, seed CKAD, web UI."""
        try:
            proc = subprocess.run(
                [str(ROOT / "lab.sh"), "up"], cwd=str(ROOT), text=True,
                capture_output=True, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            raise BackendTimeout("Starting the lab VM timed out after 15 minutes")
        if proc.returncode != 0:
            raise BackendError((proc.stderr or proc.stdout)[-2000:])

    def stop(self, timeout: int = 300) -> None:
        if self.state() == "stopped":
            return
        try:
            proc = subprocess.run(
                [limactl_binary(), "stop", self.vm_name],
                text=True, capture_output=True, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            raise BackendTimeout("Stopping the lab VM timed out")
        if proc.returncode != 0 and self.state() != "stopped":
            raise BackendError((proc.stderr or proc.stdout)[-1000:])

    def delete(self, timeout: int = 180) -> None:
        if not self.exists():
            return
        if self.state() != "stopped":
            try:
                proc = subprocess.run(
                    [limactl_binary(), "stop", self.vm_name],
                    text=True, capture_output=True, timeout=min(timeout, 300),
                )
            except subprocess.TimeoutExpired:
                raise BackendTimeout("Stopping the lab VM timed out")
            if proc.returncode != 0 and self.state() != "stopped":
                raise BackendError((proc.stderr or proc.stdout)[-1000:])
        try:
            proc = subprocess.run(
                [limactl_binary(), "delete", "-f", self.vm_name],
                text=True, capture_output=True, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            raise BackendTimeout("Deleting the lab VM timed out")
        if proc.returncode != 0 and self.exists():
            raise BackendError((proc.stderr or proc.stdout)[-1000:])

    # -- desktop / noVNC ---------------------------------------------------
    def close_desktop_tunnel(self) -> None:
        pid_file = RUN_DIR / "xfce-tunnel.pid"
        try:
            pid = int(pid_file.read_text().strip())
        except (OSError, ValueError):
            return
        try:
            os.kill(pid, 15)
        except OSError:
            pass
        try:
            pid_file.unlink()
        except OSError:
            pass

    def novnc_url(self) -> str:
        override = os.environ.get("K8S_LAB_NOVNC_URL", "").strip()
        if override:
            return override
        port = os.environ.get("K8S_LAB_NOVNC_PORT", "16082")
        return f"http://127.0.0.1:{port}/{DEFAULT_NOVNC_QUERY}"


    # -- golden image ------------------------------------------------------
    def _golden_paths(self) -> tuple[Path, Path, Path]:
        # The golden file must NOT live inside ~/.lima/<name>/: `limactl delete`
        # removes that whole directory (which would take the golden with it).
        disk = Path.home() / ".lima" / self.vm_name / "disk"
        golden_dir = Path(os.environ.get(
            "K8S_LAB_LIMA_GOLDEN_DIR",
            str(Path.home() / ".local" / "share" / "k8s-learning-labs" / "lima-golden")))
        return disk, golden_dir / "disk", golden_dir / "golden.json"

    def has_golden(self) -> bool:
        _, golden, meta = self._golden_paths()
        return golden.is_file() and meta.is_file()

    def golden_info(self) -> dict[str, Any]:
        _, golden, meta = self._golden_paths()
        if not self.has_golden():
            return {"available": False, "platform": "lima"}
        try:
            data = json.loads(meta.read_text())
        except (OSError, ValueError):
            return {"available": False, "platform": "lima"}
        data = dict(data)
        data["available"] = True
        data["platform"] = "lima"
        return data

    def delete_golden(self) -> None:
        _, golden, meta = self._golden_paths()
        for path in (golden, meta):
            try:
                path.unlink()
            except OSError:
                pass

    @staticmethod
    def _copy_disk(src: Path, dst: Path) -> None:
        """Clone a raw disk file, using the APFS clonefile shortcut when possible."""
        try:
            dst.unlink()
        except OSError:
            pass
        proc = subprocess.run(["cp", "-c", str(src), str(dst)], text=True,
                              capture_output=True, timeout=900)
        if proc.returncode != 0:
            shutil.copyfile(str(src), str(dst))

    def save_golden(self, timeout: int = 900) -> None:
        """Keep a copy of the provisioned Lima disk as the reusable golden image."""
        disk, golden, meta_file = self._golden_paths()
        if not disk.is_file():
            raise BackendError("no Lima disk exists to save as a golden image")
        was_running = self.state() == "running"
        version = ""
        if was_running:
            proc = self.run(["test", "-f", "/opt/k8s-learning-lab/provisioned"], timeout=20)
            if proc.returncode != 0:
                raise BackendError("the Lima VM is not provisioned yet; cannot save a golden image")
            try:
                ver = self.run(["kubectl", "version", "-o", "json"], timeout=30)
                if ver.returncode == 0:
                    version = str(json.loads(ver.stdout).get("serverVersion", {}).get("gitVersion") or "")
            except Exception:
                pass
            proc = subprocess.run([limactl_binary(), "stop", self.vm_name],
                                  text=True, capture_output=True, timeout=timeout)
            if proc.returncode != 0 and self.state() != "stopped":
                raise BackendError((proc.stderr or proc.stdout)[-1000:])
        golden.parent.mkdir(parents=True, exist_ok=True)
        self._copy_disk(disk, golden)
        try:
            commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                                    text=True, capture_output=True, timeout=10).stdout.strip()
        except Exception:
            commit = ""
        meta = {"platform": "lima", "createdAt": int(time.time() * 1000),
                "k8sVersion": version, "commit": commit, "disk": str(golden)}
        tmp = meta_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(meta, indent=2) + "\n")
        tmp.replace(meta_file)
        if was_running:
            proc = subprocess.run([limactl_binary(), "start", "--tty=false", self.vm_name],
                                  text=True, capture_output=True, timeout=timeout)
            if proc.returncode != 0:
                raise BackendError((proc.stderr or proc.stdout)[-1000:])


# --------------------------------------------------------------------------- KVM

DEFAULT_UBUNTU_CLOUD_IMAGE = (
    "https://cloud-images.ubuntu.com/releases/noble/release-20261213/"
    "ubuntu-24.04-server-cloudimg-amd64.img"
)
KVM_CPUS = int(os.environ.get("K8S_LAB_KVM_CPUS", "4"))
KVM_MEMORY_MIB = int(os.environ.get("K8S_LAB_KVM_MEMORY_MIB", "8192"))
KVM_DISK_GIB = int(os.environ.get("K8S_LAB_KVM_DISK_GIB", "50"))


class KvmBackend:
    """Local Linux desktop VM: a libvirt-managed KVM guest (qemu:///system).

    The VM runs an Ubuntu 24.04 cloud image with a NoCloud seed ISO and a
    qcow2 overlay (backed by the pristine cloud image) stored as libvirt
    storage-pool volumes.  It is reached over the libvirt NAT network with
    SSH; the desktop is exposed through a localhost SSH tunnel exactly like
    the macOS/Lima flow.
    """

    name = "kvm"

    def __init__(self) -> None:
        self.vm_name = VM_NAME
        self.uri = os.environ.get("K8S_LAB_LIBVIRT_URI", "qemu:///system")
        self.pool = os.environ.get("K8S_LAB_KVM_POOL", "default")
        self.network = os.environ.get("K8S_LAB_KVM_NETWORK", "default")
        self.image_url = os.environ.get("K8S_LAB_KVM_IMAGE", DEFAULT_UBUNTU_CLOUD_IMAGE)
        self.state_dir = Path(os.environ.get(
            "K8S_LAB_KVM_DIR", str(Path.home() / ".local/share/k8s-learning-labs/kvm")))
        self.ssh_key = self.state_dir / "id_ed25519"
        self.base_volume = f"{self.vm_name}-base.qcow2"
        self.disk_volume = f"{self.vm_name}.qcow2"
        self.seed_volume = f"{self.vm_name}-seed.iso"
        self.golden_volume = f"{self.vm_name}-golden.qcow2"
        self.golden_meta = self.state_dir / "golden.json"
        self._ip_cache: Optional[tuple[str, float]] = None

    # -- libvirt plumbing --------------------------------------------------
    def _virsh(self, *args: str, timeout: int = 60, check: bool = True) -> subprocess.CompletedProcess:
        try:
            proc = subprocess.run(
                ["virsh", "-c", self.uri, *args],
                text=True, capture_output=True, timeout=timeout,
            )
        except FileNotFoundError:
            raise BackendError("virsh not found; install libvirt-client / libvirt-daemon-kvm")
        if check and proc.returncode != 0:
            raise BackendError(
                (proc.stderr or proc.stdout).strip()[-1000:] or f"virsh {' '.join(args)} failed")
        return proc

    def exists(self) -> bool:
        return self._virsh("dominfo", self.vm_name, check=False).returncode == 0

    def state(self) -> str:
        if not self.exists():
            return "absent"
        proc = self._virsh("domstate", self.vm_name, check=False)
        if proc.returncode != 0:
            return "unknown"
        raw = proc.stdout.strip().lower()
        mapping = {
            "running": "running",
            "shut off": "stopped",
            "shutoff": "stopped",
            "paused": "paused",
            "in shutdown": "stopping",
            "dying": "stopping",
            "crashed": "error",
            "pmsuspended": "paused",
        }
        return mapping.get(raw, raw or "unknown")

    # -- volumes -----------------------------------------------------------
    def _volume_exists(self, name: str) -> bool:
        return self._virsh("vol-info", "--pool", self.pool, name, check=False).returncode == 0

    def _delete_volume(self, name: str) -> None:
        if self._volume_exists(name):
            self._virsh("vol-delete", "--pool", self.pool, name, timeout=120, check=False)

    def _create_volume_from_file(self, name: str, local: Path, capacity: int, fmt: str) -> None:
        if self._volume_exists(name):
            self._delete_volume(name)
        self._virsh("vol-create-as", self.pool, name, str(capacity), "--format", fmt, timeout=120)
        self._virsh("vol-upload", "--pool", self.pool, "--vol", name, str(local), timeout=1800)

    def _ensure_base_volume(self) -> None:
        if self._volume_exists(self.base_volume):
            return
        cache = self.state_dir / "cache"
        cache.mkdir(parents=True, exist_ok=True)
        image = cache / "ubuntu-24.04-server-cloudimg-amd64.img"
        if not image.exists() or image.stat().st_size < 50_000_000:
            part = image.with_suffix(".part")
            print(f"Downloading Ubuntu 24.04 cloud image from {self.image_url}", flush=True)
            proc = subprocess.run(
                ["curl", "-fL", "--retry", "3", "-o", str(part), self.image_url],
                text=True, capture_output=True, timeout=1800,
            )
            if proc.returncode != 0:
                raise BackendError((proc.stderr or proc.stdout).strip()[-1000:]
                                   or "could not download the Ubuntu cloud image")
            part.replace(image)
        capacity = max(image.stat().st_size, 5 * 1024 ** 3)
        print(f"Uploading the base image into libvirt pool {self.pool!r}", flush=True)
        self._create_volume_from_file(self.base_volume, image, capacity, "qcow2")

    def _ensure_ssh_key(self) -> None:
        if self.ssh_key.exists():
            return
        self.state_dir.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "k8s-learning-lab",
             "-f", str(self.ssh_key)],
            text=True, capture_output=True, timeout=60,
        )
        if proc.returncode != 0:
            raise BackendError((proc.stderr or proc.stdout)[-500:] or "ssh-keygen failed")
        os.chmod(self.ssh_key, 0o600)

    # -- cloud-init + domain ----------------------------------------------
    def _user_data(self) -> str:
        pubkey = Path(str(self.ssh_key) + ".pub").read_text().strip()
        return f"""#cloud-config
hostname: labs-control
fqdn: labs-control
prefer_fqdn_over_hostname: true
manage_etc_hosts: true
users:
  - default
  - name: candidate
    gecos: K8s Learning Labs candidate
    shell: /bin/bash
    groups: [adm, sudo]
    sudo: ALL=(ALL) NOPASSWD:ALL
    lock_passwd: true
    ssh_authorized_keys:
      - {pubkey}
ssh_pwauth: false
"""

    def _create_seed_iso(self) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        user_data = self.state_dir / "user-data"
        meta_data = self.state_dir / "meta-data"
        seed_iso = self.state_dir / "seed.iso"
        user_data.write_text(self._user_data())
        os.chmod(user_data, 0o600)
        meta_data.write_text("instance-id: k8s-learning-lab\nlocal-hostname: labs-control\n")
        proc = subprocess.run(
            ["cloud-localds", str(seed_iso), str(user_data), str(meta_data)],
            text=True, capture_output=True, timeout=120,
        )
        if proc.returncode != 0:
            raise BackendError((proc.stderr or proc.stdout)[-1000:] or "cloud-localds failed")
        self._create_volume_from_file(
            self.seed_volume, seed_iso, seed_iso.stat().st_size, "raw")

    def _domain_xml(self, mac: str) -> str:
        return f"""<domain type='kvm'>
  <name>{self.vm_name}</name>
  <title>K8s Learning Labs</title>
  <memory unit='MiB'>{KVM_MEMORY_MIB}</memory>
  <currentMemory unit='MiB'>{KVM_MEMORY_MIB}</currentMemory>
  <vcpu placement='static'>{KVM_CPUS}</vcpu>
  <os>
    <type arch='x86_64' machine='q35'>hvm</type>
    <boot dev='hd'/>
  </os>
  <features><acpi/><apic/></features>
  <cpu mode='host-passthrough' check='none'/>
  <clock offset='utc'/>
  <on_poweroff>destroy</on_poweroff>
  <on_reboot>restart</on_reboot>
  <on_crash>destroy</on_crash>
  <devices>
    <disk type='volume' device='disk'>
      <driver name='qemu' type='qcow2' cache='none' io='native' discard='unmap'/>
      <source pool='{self.pool}' volume='{self.disk_volume}'/>
      <target dev='vda' bus='virtio'/>
    </disk>
    <disk type='volume' device='cdrom'>
      <driver name='qemu' type='raw'/>
      <source pool='{self.pool}' volume='{self.seed_volume}'/>
      <target dev='sda' bus='sata'/>
      <readonly/>
    </disk>
    <interface type='network'>
      <mac address='{mac}'/>
      <source network='{self.network}'/>
      <model type='virtio'/>
    </interface>
    <serial type='pty'/>
    <console type='pty'/>
    <rng model='virtio'><backend model='random'>/dev/urandom</backend></rng>
    <memballoon model='virtio'/>
  </devices>
</domain>
"""

    def create_vm(self) -> None:
        if self.exists():
            return
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self._ensure_ssh_key()
        self._ensure_base_volume()
        golden = self._golden_info()
        backing = self.golden_volume if golden else self.base_volume
        if self._volume_exists(self.disk_volume):
            self._delete_volume(self.disk_volume)
        self._virsh(
            "vol-create-as", self.pool, self.disk_volume, f"{KVM_DISK_GIB}G",
            "--format", "qcow2",
            "--backing-vol", backing,
            "--backing-vol-format", "qcow2",
            timeout=120,
        )
        self._create_seed_iso()
        mac = ((golden or {}).get("mac")
               or os.environ.get("K8S_LAB_KVM_MAC", "52:54:00:6b:38:4c"))
        # A stable MAC + libvirt DHCP reservation keeps the guest IP (and the
        # kubeadm API-server certificate SANs) identical after a golden restore.
        self._ensure_dhcp_reservation(mac, (golden or {}).get("ip"))
        xml_file = self.state_dir / f"{self.vm_name}.xml"
        xml_file.write_text(self._domain_xml(mac))
        self._virsh("define", str(xml_file), timeout=120)

    # -- guest access ------------------------------------------------------
    @staticmethod
    def _parse_ip(text: str) -> Optional[str]:
        match = re.search(r"\bipv4\s+(\d{1,3}(?:\.\d{1,3}){3})/", text)
        return match.group(1) if match else None

    def guest_ip(self, refresh: bool = False) -> Optional[str]:
        if (not refresh and self._ip_cache
                and time.monotonic() - self._ip_cache[1] < 30):
            return self._ip_cache[0]
        ip: Optional[str] = None
        for args in (("domifaddr", self.vm_name, "--source", "lease"),
                     ("domifaddr", self.vm_name)):
            proc = self._virsh(*args, timeout=20, check=False)
            if proc.returncode == 0:
                ip = self._parse_ip(proc.stdout)
                if ip:
                    break
        if ip:
            self._ip_cache = (ip, time.monotonic())
        return ip

    def _ssh_command_for(self, ip: str, tty: bool = False) -> list[str]:
        command = [
            "ssh", "-i", str(self.ssh_key),
            "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no",
            "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
            "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=30",
            "-o", "IdentitiesOnly=yes",
        ]
        if tty:
            command += ["-tt"]
        return command + [f"candidate@{ip}"]

    def run(self, args: list[str], timeout: int = 60, sudo: bool = False) -> subprocess.CompletedProcess:
        ip = self.guest_ip()
        if not ip:
            return subprocess.CompletedProcess(
                args, 255, "", "cannot determine the KVM VM IP address (is it running?)")
        remote = ("sudo -n " if sudo else "") + shlex.join(args)
        command = self._ssh_command_for(ip) + [remote]
        env = os.environ.copy()
        env.setdefault("LANG", "en_US.UTF-8")
        return subprocess.run(command, text=True, capture_output=True, timeout=timeout, env=env)

    def terminal_command(self) -> list[str]:
        ip = self.guest_ip()
        if not ip:
            raise BackendError("The KVM VM is not running (no IP address)")
        return self._ssh_command_for(ip, tty=True) + ["bash", "-l"]

    # -- golden image ------------------------------------------------------
    def _golden_info(self) -> Optional[dict[str, Any]]:
        try:
            data = json.loads(self.golden_meta.read_text())
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict) or not self._volume_exists(self.golden_volume):
            return None
        return data

    def has_golden(self) -> bool:
        return self._golden_info() is not None

    def golden_info(self) -> dict[str, Any]:
        info = self._golden_info()
        if not info:
            return {"available": False, "platform": "kvm"}
        out = dict(info)
        out["available"] = True
        out["platform"] = "kvm"
        return out

    def delete_golden(self) -> None:
        if self._volume_exists(self.golden_volume):
            self._virsh("vol-delete", "--pool", self.pool, self.golden_volume,
                        timeout=120, check=False)
        try:
            self.golden_meta.unlink()
        except OSError:
            pass

    def _vm_mac(self) -> str:
        xml = self._virsh("dumpxml", self.vm_name).stdout
        match = re.search(r"<mac address=['\"]([^'\"]+)['\"]", xml)
        if not match:
            raise BackendError("could not read the VM MAC address from the libvirt XML")
        return match.group(1)

    def _ensure_dhcp_reservation(self, mac: str, ip: Optional[str] = None) -> str:
        """Give the VM a stable libvirt DHCP reservation and return the IP."""
        import ipaddress
        import xml.etree.ElementTree as ET

        root = ET.fromstring(self._virsh("net-dumpxml", self.network).stdout)
        hosts = root.findall("./ip/dhcp/host")
        for host in hosts:
            if (host.get("mac") or "").lower() == mac.lower():
                return host.get("ip") or ""
        used = {host.get("ip") for host in hosts if host.get("ip")}
        if not ip:
            for ipnode in root.findall("./ip"):
                address = ipnode.get("address") or ""
                if not address or ":" in address:
                    continue
                prefix = ipnode.get("prefix") or "24"
                rng = ipnode.find("./dhcp/range")
                if rng is None:
                    continue
                start, end = rng.get("start"), rng.get("end")
                if not start or not end:
                    continue
                for number in range(int(ipaddress.ip_address(end)),
                                    int(ipaddress.ip_address(start)) - 1, -1):
                    candidate = str(ipaddress.ip_address(number))
                    if candidate != address and candidate not in used:
                        ip = candidate
                        break
                if ip:
                    break
        if not ip:
            raise BackendError(
                f"could not find a free address in libvirt network {self.network!r}")
        host_xml = f"<host mac='{mac}' name='{self.vm_name}' ip='{ip}'/>"
        self._virsh("net-update", self.network, "add", "ip-dhcp-host", host_xml,
                    "--live", "--config", timeout=60)
        return ip

    def _k8s_version(self) -> str:
        try:
            proc = self.run(["kubectl", "version", "-o", "json"], timeout=30)
            if proc.returncode == 0:
                return str(json.loads(proc.stdout).get("serverVersion", {}).get("gitVersion") or "")
        except Exception:
            pass
        return ""

    @staticmethod
    def _repo_commit() -> str:
        try:
            proc = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                                  text=True, capture_output=True, timeout=10)
            return proc.stdout.strip() if proc.returncode == 0 else ""
        except Exception:
            return ""

    def save_golden(self, timeout: int = 900) -> None:
        """Snapshot the current provisioned VM disk as the reusable golden image.

        The VM is stopped for the volume clone, then started again.  The guest
        MAC and DHCP reservation are recorded/reused so the kubeadm
        certificates remain valid when a golden image is restored.
        """
        if not self.exists():
            raise BackendError("no KVM VM exists to save as a golden image")
        if self.run(["test", "-f", "/opt/k8s-learning-lab/provisioned"],
                    timeout=20).returncode != 0:
            raise BackendError("the VM is not provisioned yet; cannot save a golden image")
        ip = self.guest_ip(refresh=True) or self.wait_for_ip(60)
        mac = self._vm_mac()
        version = self._k8s_version()
        was_running = self.state() == "running"
        if was_running:
            self.stop(timeout=300)
        try:
            self._delete_volume(self.golden_volume)
            self._virsh("vol-clone", "--pool", self.pool, self.disk_volume,
                        self.golden_volume, timeout=timeout)
            self._ensure_dhcp_reservation(mac, ip)
            meta = {
                "platform": "kvm",
                "createdAt": int(time.time() * 1000),
                "k8sVersion": version,
                "commit": self._repo_commit(),
                "mac": mac,
                "ip": ip,
                "sizeGiB": KVM_DISK_GIB,
                "volume": self.golden_volume,
            }
            tmp = self.golden_meta.with_suffix(".tmp")
            tmp.write_text(json.dumps(meta, indent=2) + "\n")
            tmp.replace(self.golden_meta)
        finally:
            if was_running:
                self.start(timeout=600)
                self.wait_cluster_ready(timeout=600)

    # -- lifecycle ---------------------------------------------------------
    def wait_for_ip(self, timeout: int = 180) -> str:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            ip = self.guest_ip(refresh=True)
            if ip:
                return ip
            time.sleep(2)
        raise BackendTimeout("the KVM VM did not get a libvirt DHCP lease")

    def wait_for_ssh(self, timeout: int = 300) -> None:
        deadline = time.monotonic() + timeout
        last = "timeout"
        while time.monotonic() < deadline:
            ip = self.guest_ip(refresh=True)
            if ip:
                try:
                    proc = subprocess.run(
                        self._ssh_command_for(ip) + ["true"],
                        text=True, capture_output=True, timeout=12,
                    )
                    if proc.returncode == 0:
                        return
                    last = (proc.stderr or "").strip()[-200:]
                except subprocess.TimeoutExpired:
                    last = "ssh timeout"
            time.sleep(3)
        raise BackendTimeout(f"SSH to the KVM VM did not become ready ({last})")

    def start(self, timeout: int = 600) -> None:
        state = self.state()
        if state == "running":
            return
        if state == "paused":
            self._virsh("resume", self.vm_name, timeout=60)
            self.wait_for_ssh(timeout=min(timeout, 120))
            return
        self._ip_cache = None
        self._virsh("start", self.vm_name, timeout=120)
        self.wait_for_ip(timeout=min(timeout, 180))
        self.wait_for_ssh(timeout=timeout)

    def stop(self, timeout: int = 300) -> None:
        if self.state() in ("stopped", "absent"):
            return
        proc = self._virsh("shutdown", self.vm_name, timeout=60, check=False)
        if proc.returncode != 0 and self.state() not in ("stopped", "absent"):
            raise BackendError((proc.stderr or proc.stdout).strip()[-1000:]
                               or "virsh shutdown failed")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.state() in ("stopped", "absent"):
                self._ip_cache = None
                return
            time.sleep(2)
        raise BackendTimeout(
            "the KVM VM did not shut down in time; inspect it with: "
            f"virsh -c {self.uri} console {self.vm_name}")

    def delete(self, timeout: int = 300) -> None:
        if not self.exists():
            return
        if self.state() != "stopped":
            try:
                self.stop(timeout=min(timeout, 300))
            except BackendError:
                self._virsh("destroy", self.vm_name, timeout=60, check=False)
        self._virsh("undefine", self.vm_name, timeout=120, check=False)
        self._delete_volume(self.disk_volume)
        self._delete_volume(self.seed_volume)
        self._ip_cache = None

    # -- provisioning ------------------------------------------------------
    def sync_repo(self) -> None:
        """Copy this checkout into the VM at /lab (the Lima flow mounts it)."""
        ip = self.guest_ip()
        if not ip:
            raise BackendError("cannot sync the repository: the KVM VM has no IP address")
        excludes = [
            "--exclude=./.venv", "--exclude=./.tools", "--exclude=./.run",
            "--exclude=./.state", "--exclude=./.pytest_cache",
            "--exclude=./tests/artifacts", "--exclude=__pycache__",
            "--exclude=*.pyc", "--exclude=./.DS_Store",
        ]
        tar = subprocess.Popen(
            ["tar", "-C", str(ROOT), "-czf", "-", *excludes, "."],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        try:
            proc = subprocess.run(
                self._ssh_command_for(ip)
                + ["sudo -n mkdir -p /lab && sudo -n tar -xzf - -C /lab"],
                stdin=tar.stdout, text=True, capture_output=True, timeout=300,
            )
        finally:
            if tar.stdout:
                tar.stdout.close()
            tar.wait()
        if proc.returncode != 0:
            raise BackendError((proc.stderr or proc.stdout).strip()[-1000:]
                               or "could not copy the repository into the VM")

    def wait_cluster_ready(self, timeout: int = 600) -> None:
        """Wait for the seeded cluster infrastructure after a VM power cycle."""
        script = (
            "export KUBECONFIG=/home/candidate/.kube/config; "
            "kubectl get --raw=/readyz >/dev/null 2>&1 && "
            "[ \"$(kubectl get nodes --no-headers 2>/dev/null | awk '$2==\"Ready\"' | wc -l)\" -ge 3 ] && "
            "kubectl -n kube-system rollout status daemonset/cilium --timeout=1s >/dev/null 2>&1 && "
            "kubectl -n ingress-nginx rollout status deployment/ingress-nginx-controller --timeout=1s >/dev/null 2>&1 && "
            "kubectl -n nginx-gateway rollout status deployment/ngf-nginx-gateway-fabric --timeout=1s >/dev/null 2>&1"
        )
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                proc = self.run(["bash", "-lc", script], timeout=25)
                if proc.returncode == 0:
                    return
            except subprocess.TimeoutExpired:
                pass
            time.sleep(5)

    def ensure_vm(self, timeout: int = 1800) -> None:
        """Create the VM if needed, boot it, sync /lab and provision it once."""
        started = time.monotonic()
        created = not self.exists()
        if created:
            write_setup("starting", 1, 6, "Creating the lab VM",
                        "Creating the Ubuntu 24.04 KVM virtual machine (cloud image + NoCloud seed)")
            self.create_vm()
        if self.state() != "running":
            write_setup("provisioning", 2, 6, "Starting the lab VM",
                        "Booting the KVM virtual machine")
            self.start(timeout=min(600, max(120, int(timeout - (time.monotonic() - started)))))
        else:
            self.wait_for_ssh(timeout=120)
        self.sync_repo()
        marker = self.run(["test", "-f", "/opt/k8s-learning-lab/provisioned"], timeout=20)
        if marker.returncode != 0:
            write_setup("provisioning", 3, 6, "Installing Kubernetes 1.37.4",
                        "First-boot provisioning runs inside the VM (this can take a while)")
            remaining = max(120, int(timeout - (time.monotonic() - started)))
            proc = self.run(["bash", "/lab/setup/provision.sh"], timeout=remaining, sudo=True)
            if proc.returncode != 0:
                raise BackendError((proc.stderr or proc.stdout).strip()[-2000:]
                                   or "provision.sh failed")
        self.wait_cluster_ready(
            timeout=max(120, int(timeout - (time.monotonic() - started))))
        clear_setup()

    def ensure_running(self, timeout: int = 1800) -> None:
        """Run ``lab.sh up`` (as the Lima backend does) for server-triggered Starts."""
        try:
            proc = subprocess.run(
                [str(ROOT / "lab.sh"), "up"], cwd=str(ROOT), text=True,
                capture_output=True, timeout=timeout,
                env={**os.environ, "K8S_LAB_PLATFORM": "kvm"},
            )
        except subprocess.TimeoutExpired:
            raise BackendTimeout("Starting the lab VM timed out after 15 minutes")
        if proc.returncode != 0:
            raise BackendError((proc.stderr or proc.stdout)[-2000:])

    # -- desktop / noVNC ---------------------------------------------------
    def close_desktop_tunnel(self) -> None:
        pid_file = RUN_DIR / "xfce-tunnel.pid"
        try:
            pid = int(pid_file.read_text().strip())
        except (OSError, ValueError):
            return
        try:
            os.kill(pid, 15)
        except OSError:
            pass
        try:
            pid_file.unlink()
        except OSError:
            pass

    def novnc_url(self) -> str:
        override = os.environ.get("K8S_LAB_NOVNC_URL", "").strip()
        if override:
            return override
        port = os.environ.get("K8S_LAB_NOVNC_PORT", "16082")
        return f"http://127.0.0.1:{port}/{DEFAULT_NOVNC_QUERY}"


# ----------------------------------------------------------------------- KubeVirt


class KubeVirtBackend:
    """OpenShift Virtualization backend.

    Kubernetes objects are read with the Python client; VM start/stop use the
    KubeVirt ``virtctl`` CLI (which is shipped in the web image) so operators
    get exactly the same behaviour as the documented manual workflow.
    """

    name = "openshift"
    VM_GROUP = "kubevirt.io"
    VM_VERSION = "v1"
    VM_PLURAL = "virtualmachines"
    ROUTE_GROUP = "route.openshift.io"
    ROUTE_VERSION = "v1"
    ROUTE_PLURAL = "routes"
    TEMPLATE_GROUP = "template.openshift.io"
    TEMPLATE_VERSION = "v1"
    TEMPLATE_PLURAL = "processedtemplates"
    TEMPLATE_NAME = "k8s-learning-lab-vm"

    def __init__(self) -> None:
        self.vm_name = VM_NAME
        self.namespace = (os.environ.get("K8S_LAB_NAMESPACE")
                          or self._read_namespace() or "k8s-learning-labs")
        self.ssh_host = os.environ.get(
            "K8S_LAB_SSH_HOST", f"{self.vm_name}-ssh.{self.namespace}.svc")
        self.ssh_port = int(os.environ.get("K8S_LAB_SSH_PORT", "22"))
        self.ssh_user = os.environ.get("K8S_LAB_SSH_USER", "candidate")
        self.ssh_key = os.environ.get("K8S_LAB_SSH_KEY", "")
        self.virtctl = os.environ.get("VIRTCTL", "virtctl")
        self.repo_url = os.environ.get("K8S_LAB_REPO_URL", DEFAULT_REPO_URL)
        self.repo_branch = os.environ.get("K8S_LAB_REPO_BRANCH", DEFAULT_REPO_BRANCH)
        self._api_client: Any = None
        self._custom: Any = None
        self._core: Any = None
        self._dynamic: Any = None
        self._kubeconfig: Optional[Path] = None

    # -- cluster plumbing --------------------------------------------------
    @staticmethod
    def _read_namespace() -> Optional[str]:
        try:
            return (SERVICE_ACCOUNT_DIR / "namespace").read_text().strip()
        except OSError:
            return None

    def _clients(self):
        if self._custom is None:
            from kubernetes import client, config  # imported lazily: Lima mode never needs it
            try:
                config.load_incluster_config()
            except Exception:
                config.load_kube_config()
            self._api_client = client.ApiClient()
            self._custom = client.CustomObjectsApi(self._api_client)
            self._core = client.CoreV1Api(self._api_client)
            from kubernetes import dynamic
            self._dynamic = dynamic.DynamicClient(self._api_client)
        return self._custom, self._core, self._dynamic

    def _kubeconfig_path(self) -> str:
        """Write a kubeconfig for virtctl from the in-cluster service account."""
        if self._kubeconfig and self._kubeconfig.exists():
            return str(self._kubeconfig)
        env_path = os.environ.get("K8S_LAB_KUBECONFIG", "").strip()
        if env_path:
            self._kubeconfig = Path(env_path)
            return env_path
        host = os.environ.get("KUBERNETES_SERVICE_HOST")
        port = os.environ.get("KUBERNETES_SERVICE_PORT", "443")
        if not host:
            # Running the backend outside a cluster (developer laptop): use the
            # user's normal kubeconfig.
            default = Path.home() / ".kube" / "config"
            return str(default)
        path = Path("/tmp/k8s-learning-labs-kubeconfig.yaml")
        if not path.exists():
            text = "\n".join([
                "apiVersion: v1",
                "kind: Config",
                "clusters:",
                "- name: in-cluster",
                "  cluster:",
                f"    server: https://{host}:{port}",
                f"    certificate-authority: {SERVICE_ACCOUNT_DIR / 'ca.crt'}",
                "contexts:",
                "- name: in-cluster",
                "  context:",
                "    cluster: in-cluster",
                "    user: in-cluster",
                f"    namespace: {self.namespace}",
                "current-context: in-cluster",
                "users:",
                "- name: in-cluster",
                "  user:",
                f"    tokenFile: {SERVICE_ACCOUNT_DIR / 'token'}",
                "",
            ])
            path.write_text(text)
            os.chmod(path, 0o600)
        self._kubeconfig = path
        return str(path)

    # -- discovery ---------------------------------------------------------
    def _vm(self) -> Optional[dict[str, Any]]:
        from kubernetes.client.rest import ApiException

        custom, _, _ = self._clients()
        try:
            return custom.get_namespaced_custom_object(
                self.VM_GROUP, self.VM_VERSION, self.namespace, self.VM_PLURAL, self.vm_name)
        except ApiException as exc:
            if exc.status == 404:
                return None
            raise BackendError(f"Kubernetes API error: {exc.reason or exc}")

    def exists(self) -> bool:
        try:
            return self._vm() is not None
        except Exception:
            return False

    def state(self) -> str:
        try:
            vm = self._vm()
        except Exception:
            return "unknown"
        if vm is None:
            return "absent"
        status = str((vm.get("status") or {}).get("printableStatus") or "").strip()
        mapping = {
            "running": "running",
            "stopped": "stopped",
            "stopping": "stopping",
            "starting": "starting",
            "provisioning": "provisioning",
            "pendingunschedulable": "starting",
            "migrating": "running",
            "paused": "starting",
            "waitingforvolume": "starting",
            "datavolumeerror": "error",
            "vmerror": "error",
            "errorunschedulable": "error",
            "errormisconfigured": "error",
            "errordataearning": "error",
            "errorenschedulable": "error",
            "error": "error",
        }
        return mapping.get(status.lower(), status.lower() or "unknown")

    # -- guest access ------------------------------------------------------
    def _ssh_command(self, tty: bool = False) -> list[str]:
        command = [
            "ssh", "-i", self.ssh_key, "-p", str(self.ssh_port),
            "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no",
            "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
            "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=30",
        ]
        if tty:
            command += ["-tt"]
        return command

    def run(self, args: list[str], timeout: int = 60, sudo: bool = False) -> subprocess.CompletedProcess:
        remote = ("sudo -n " if sudo else "") + shlex.join(args)
        command = self._ssh_command() + [f"{self.ssh_user}@{self.ssh_host}", remote]
        env = os.environ.copy()
        env.setdefault("LANG", "en_US.UTF-8")
        return subprocess.run(command, text=True, capture_output=True, timeout=timeout, env=env)

    def terminal_command(self) -> list[str]:
        return self._ssh_command(tty=True) + [f"{self.ssh_user}@{self.ssh_host}", "bash -l"]

    def wait_for_ssh(self, timeout: int = 300) -> None:
        deadline = time.monotonic() + timeout
        last: Optional[str] = None
        while time.monotonic() < deadline:
            try:
                proc = self.run(["true"], timeout=12)
                if proc.returncode == 0:
                    return
                last = (proc.stderr or "").strip()[-200:]
            except (subprocess.TimeoutExpired, OSError) as exc:
                last = str(exc)
            time.sleep(3)
        raise BackendTimeout(f"SSH to {self.ssh_host} did not become ready: {last or 'timeout'}")

    def wait_for_provision(self, timeout: int = 1500) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                proc = self.run(["test", "-f", "/opt/k8s-learning-lab/provisioned"], timeout=20)
            except subprocess.TimeoutExpired:
                proc = None
            if proc is not None and proc.returncode == 0:
                return
            time.sleep(5)
        raise BackendTimeout(
            "The VM booted but first-boot provisioning did not finish. "
            "Inspect /var/log/k8s-learning-lab-bootstrap.log inside the VM.")

    def wait_cluster_ready(self, timeout: int = 600) -> None:
        """Wait for the seeded cluster infrastructure after a VM power cycle."""
        script = (
            "export KUBECONFIG=/home/candidate/.kube/config; "
            "kubectl get --raw=/readyz >/dev/null 2>&1 && "
            "[ \"$(kubectl get nodes --no-headers 2>/dev/null | awk '$2==\"Ready\"' | wc -l)\" -ge 3 ] && "
            "kubectl -n kube-system rollout status daemonset/cilium --timeout=1s >/dev/null 2>&1 && "
            "kubectl -n ingress-nginx rollout status deployment/ingress-nginx-controller --timeout=1s >/dev/null 2>&1 && "
            "kubectl -n nginx-gateway rollout status deployment/ngf-nginx-gateway-fabric --timeout=1s >/dev/null 2>&1"
        )
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                proc = self.run(["bash", "-lc", script], timeout=25)
                if proc.returncode == 0:
                    return
            except subprocess.TimeoutExpired:
                pass
            time.sleep(5)

    # -- VM lifecycle ------------------------------------------------------
    def _virtctl(self, args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
        command = [self.virtctl] + args
        env = os.environ.copy()
        env["KUBECONFIG"] = self._kubeconfig_path()
        try:
            proc = subprocess.run(command, text=True, capture_output=True, timeout=timeout, env=env)
        except FileNotFoundError:
            raise BackendError(
                "virtctl is not installed in the web image; rebuild the image with deploy/openshift")
        if proc.returncode != 0:
            raise BackendError((proc.stderr or proc.stdout).strip()[-1000:] or "virtctl failed")
        return proc

    def _patch_vm(self, body: dict[str, Any]) -> None:
        custom, _, _ = self._clients()
        custom.patch_namespaced_custom_object(
            self.VM_GROUP, self.VM_VERSION, self.namespace, self.VM_PLURAL, self.vm_name, body)

    def _wait_for_state(self, wanted: set[str], timeout: int) -> None:
        deadline = time.monotonic() + timeout
        current = self.state()
        while time.monotonic() < deadline:
            current = self.state()
            if current in wanted:
                return
            time.sleep(3)
        raise BackendTimeout(f"VM {self.vm_name} did not reach {sorted(wanted)} (now {current})")

    def start(self, timeout: int = 900) -> None:
        """Start a halted VM with virtctl and wait for the Running status."""
        if self.state() == "running":
            return
        self._virtctl(["start", self.vm_name, "-n", self.namespace], timeout=120)
        self._wait_for_state({"running"}, timeout)

    def stop(self, timeout: int = 300) -> None:
        if self.state() == "stopped":
            return
        self._virtctl(["stop", self.vm_name, "-n", self.namespace], timeout=120)
        self._wait_for_state({"stopped"}, timeout)

    def delete(self, timeout: int = 300) -> None:
        from kubernetes.client.rest import ApiException

        if not self.exists():
            return
        if self.state() not in ("stopped", "absent"):
            try:
                self.stop(timeout=min(timeout, 300))
            except Exception:
                pass
        custom, _, _ = self._clients()
        try:
            custom.delete_namespaced_custom_object(
                self.VM_GROUP, self.VM_VERSION, self.namespace, self.VM_PLURAL, self.vm_name)
        except ApiException as exc:
            if exc.status != 404:
                raise BackendError(f"Deleting the VM failed: {exc.reason or exc}")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not self.exists():
                return
            time.sleep(2)
        raise BackendTimeout("The VirtualMachine object was not removed in time")

    # -- creation from the OpenShift Template ------------------------------
    def _template_body(self) -> dict[str, Any]:
        import yaml

        path = ROOT / "deploy" / "openshift" / "kubevirt-template.yaml"
        template = yaml.safe_load(path.read_text())
        for parameter in template.get("parameters", []):
            name = parameter.get("name")
            if name == "NAME":
                parameter["value"] = self.vm_name
            elif name == "NAMESPACE":
                parameter["value"] = self.namespace
            elif name == "REPO_URL":
                parameter["value"] = self.repo_url
            elif name == "REPO_BRANCH":
                parameter["value"] = self.repo_branch
            elif name == "STORAGE_CLASS":
                storage_class = os.environ.get("K8S_LAB_STORAGE_CLASS", "").strip()
                if storage_class:
                    parameter["value"] = storage_class
            elif name == "SSH_PUBKEY":
                key_path = os.environ.get("K8S_LAB_SSH_PUBKEY_FILE", "")
                if not key_path and self.ssh_key:
                    key_path = self.ssh_key + ".pub"
                try:
                    parameter["value"] = Path(key_path).read_text().strip()
                except OSError as exc:
                    raise BackendError(f"Could not read the lab SSH public key: {exc}")
        return template

    def _process_template(self) -> list[dict[str, Any]]:
        custom, _, _ = self._clients()
        try:
            result = custom.create_namespaced_custom_object(
                self.TEMPLATE_GROUP, self.TEMPLATE_VERSION, self.namespace,
                self.TEMPLATE_PLURAL, self._template_body())
        except Exception as exc:  # ApiException, but keep the message readable
            raise BackendError(f"Processing the VM template failed: {exc}")
        # The in-cluster processedtemplates endpoint returns a Template with
        # ``objects``; ``oc process`` flattens the same result into a List.
        return list(result.get("objects") or result.get("items") or [])

    def _create_object(self, obj: dict[str, Any]) -> None:
        from kubernetes.client.rest import ApiException

        api_version = obj.get("apiVersion", "v1")
        kind = obj["kind"]
        metadata = obj.setdefault("metadata", {})
        metadata.setdefault("namespace", self.namespace)
        try:
            resource = self._dynamic.resources.get(api_version=api_version, kind=kind)
        except Exception as exc:
            raise BackendError(f"The cluster does not know {api_version} {kind}: {exc}")
        try:
            resource.create(body=obj, namespace=self.namespace)
        except ApiException as exc:
            if exc.status != 409:
                raise BackendError(f"Creating {kind} {obj.get('metadata', {}).get('name')} failed: {exc.reason or exc}")
            # Already there (e.g. a retried create): leave it in place.

    def create_vm(self) -> None:
        """Process the OpenShift Template and create its objects."""
        objects = self._process_template()
        if self.has_golden():
            # Boot from the provisioned golden PVC: swap the Ubuntu DataSource
            # clone for a clone of the golden DataVolume (same storage spec).
            for obj in objects:
                if obj.get("kind") != "VirtualMachine":
                    continue
                for template_dv in (obj.get("spec") or {}).get("dataVolumeTemplates", []) or []:
                    dv_spec = template_dv.setdefault("spec", {})
                    dv_spec.pop("sourceRef", None)
                    dv_spec["source"] = {
                        "pvc": {"name": self.golden_name, "namespace": self.namespace}
                    }
        # The cloud-init Secret must exist before the VM is scheduled.
        objects.sort(key=lambda item: 0 if item.get("kind") == "Secret" else 1)
        for obj in objects:
            if obj.get("kind") in (None, ""):
                continue
            self._create_object(obj)

    # -- golden image ------------------------------------------------------
    @property
    def golden_name(self) -> str:
        return f"{self.vm_name}-golden"

    def _golden_dv(self) -> Optional[dict[str, Any]]:
        from kubernetes.client.rest import ApiException

        custom, _, _ = self._clients()
        try:
            return custom.get_namespaced_custom_object(
                "cdi.kubevirt.io", "v1beta1", self.namespace, "datavolumes", self.golden_name)
        except ApiException as exc:
            if exc.status == 404:
                return None
            raise BackendError(f"Kubernetes API error: {exc.reason or exc}")

    def has_golden(self) -> bool:
        try:
            dv = self._golden_dv()
        except Exception:
            return False
        return bool(dv) and str((dv.get("status") or {}).get("phase")) == "Succeeded"

    def golden_info(self) -> dict[str, Any]:
        try:
            dv = self._golden_dv()
        except Exception:
            dv = None
        if not dv or str((dv.get("status") or {}).get("phase")) != "Succeeded":
            return {"available": False, "platform": "openshift"}
        ann = (dv.get("metadata") or {}).get("annotations") or {}
        return {
            "available": True, "platform": "openshift", "name": self.golden_name,
            "k8sVersion": ann.get("k8s-learning-lab/k8s-version", ""),
            "commit": ann.get("k8s-learning-lab/commit", ""),
            "createdAt": ann.get("k8s-learning-lab/created-at", ""),
            "namespace": self.namespace,
        }

    def delete_golden(self) -> None:
        from kubernetes.client.rest import ApiException

        custom, _, _ = self._clients()
        if self._golden_dv() is None:
            return
        try:
            custom.delete_namespaced_custom_object(
                "cdi.kubevirt.io", "v1beta1", self.namespace, "datavolumes", self.golden_name)
        except ApiException as exc:
            if exc.status != 404:
                raise BackendError(f"Deleting the golden DataVolume failed: {exc.reason or exc}")
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            if self._golden_dv() is None:
                return
            time.sleep(2)

    def save_golden(self, timeout: int = 900) -> None:
        """Clone the provisioned VM PVC into a reusable golden DataVolume."""
        custom, _, _ = self._clients()
        if not self.exists():
            raise BackendError("no KubeVirt VM exists to save as a golden image")
        try:
            vm_dv = custom.get_namespaced_custom_object(
                "cdi.kubevirt.io", "v1beta1", self.namespace, "datavolumes", self.vm_name)
        except Exception as exc:
            raise BackendError(f"Could not read the VM DataVolume: {exc}")
        storage = json.loads(json.dumps((vm_dv.get("spec") or {}).get("storage") or {
            "resources": {"requests": {"storage": "30Gi"}}}))
        version = ""
        try:
            proc = self.run(["kubectl", "version", "-o", "json"], timeout=30)
            if proc.returncode == 0:
                version = str(json.loads(proc.stdout).get("serverVersion", {}).get("gitVersion") or "")
        except Exception:
            pass
        was_running = self.state() == "running"
        if was_running:
            self.stop(timeout=300)
        try:
            self.delete_golden()
            body = {
                "apiVersion": "cdi.kubevirt.io/v1beta1",
                "kind": "DataVolume",
                "metadata": {
                    "name": self.golden_name,
                    "labels": {"app": "k8s-learning-lab", "k8s-learning-lab/golden": "true"},
                    "annotations": {
                        "k8s-learning-lab/k8s-version": version,
                        "k8s-learning-lab/created-at": str(int(time.time() * 1000)),
                    },
                },
                "spec": {
                    "source": {"pvc": {"name": self.vm_name, "namespace": self.namespace}},
                    "storage": storage,
                },
            }
            custom.create_namespaced_custom_object(
                "cdi.kubevirt.io", "v1beta1", self.namespace, "datavolumes", body)
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                dv = self._golden_dv()
                phase = str(((dv or {}).get("status") or {}).get("phase") or "")
                if phase == "Succeeded":
                    break
                if phase == "Failed":
                    raise BackendError("the golden DataVolume clone failed")
                time.sleep(4)
            else:
                raise BackendTimeout("the golden DataVolume clone did not finish in time")
        finally:
            if was_running:
                self.start(timeout=900)
                self.wait_for_ssh(timeout=300)

    def ensure_running(self, timeout: int = 1800) -> None:
        """Create the VM if needed, boot it, wait for provisioned Kubernetes."""
        started = time.monotonic()
        created = False
        if not self.exists():
            write_setup("provisioning", 2, 6, "Creating the KubeVirt lab VM",
                        "Processing the OpenShift Template and cloning the Ubuntu image")
            self.create_vm()
            created = True
        if self.state() != "running":
            write_setup("provisioning", 3, 6, "Starting the KubeVirt lab VM",
                        "The virtual machine is booting Ubuntu 24.04")
            self.start(timeout=900)
        self.wait_for_ssh(timeout=600)
        write_setup("provisioning", 3, 6, "Installing Kubernetes 1.37.4",
                    "First-boot provisioning runs inside the VM (this can take a while)")
        remaining = max(120, int(timeout - (time.monotonic() - started)))
        self.wait_for_provision(timeout=remaining)
        if not created:
            # A power cycle needs the worker containers and add-ons to settle.
            self.wait_cluster_ready(timeout=600)
        clear_setup()
        if not self.has_golden() and os.environ.get("K8S_LAB_AUTOSAVE", "1") != "0":
            try:
                print("Saving a golden DataVolume of the provisioned VM (one-time) ...", flush=True)
                self.save_golden(timeout=min(900, max(120, int(timeout))))
            except Exception as exc:  # a cache failure must never break a working lab
                print(f"warning: could not save golden image: {exc}", flush=True)

    # -- desktop / noVNC ---------------------------------------------------
    def close_desktop_tunnel(self) -> None:
        return

    def novnc_url(self) -> str:
        override = os.environ.get("K8S_LAB_NOVNC_URL", "").strip()
        if override:
            return override
        try:
            custom, _, _ = self._clients()
            route = custom.get_namespaced_custom_object(
                self.ROUTE_GROUP, self.ROUTE_VERSION, self.namespace,
                self.ROUTE_PLURAL, "k8s-learning-lab-novnc")
            host = str((route.get("spec") or {}).get("host") or "")
            if host:
                scheme = "https" if (route.get("spec") or {}).get("tls") else "http"
                url = f"{scheme}://{host}/{DEFAULT_NOVNC_QUERY}"
                try:
                    web_route = custom.get_namespaced_custom_object(
                        self.ROUTE_GROUP, self.ROUTE_VERSION, self.namespace,
                        self.ROUTE_PLURAL, "k8s-learning-lab")
                    web_host = str((web_route.get("spec") or {}).get("host") or "")
                except Exception:
                    web_host = ""
                if web_host:
                    # Route the RFB WebSocket through the web pod's /ws/novnc
                    # relay, where uvicorn's 20 s pings keep the router tunnel
                    # from being dropped while the desktop is idle.
                    url += f"&host={web_host}&path=ws/novnc"
                return url
        except Exception:
            pass
        return ""
