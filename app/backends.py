"""VM backends for K8s Learning Labs.

The web UI talks to its lab VM through one small interface so the same
FastAPI app can run in two places:

``lima``
    The original macOS + Lima workstation flow (``limactl shell`` / a local
    OpenSSH tunnel to noVNC).

``openshift``
    OpenShift Virtualization (KubeVirt).  The lab VM is a ``VirtualMachine``
    object, started/stopped with ``virtctl``, reached over a Kubernetes
    ``Service`` and exposed to browsers with OpenShift ``Route`` objects.

Environment variables
---------------------
K8S_LAB_PLATFORM       ``lima`` or ``openshift`` (default: auto-detected)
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
import shlex
import shutil
import subprocess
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
DEFAULT_REPO_BRANCH = "linux-kubevirt"
DEFAULT_NOVNC_QUERY = "vnc.html?autoconnect=true&resize=remote&reconnect=true"


class BackendError(RuntimeError):
    """A VM operation failed in a way worth surfacing to the web UI."""


class BackendTimeout(BackendError):
    """A VM operation did not finish within its deadline."""


def platform_name() -> str:
    value = os.environ.get("K8S_LAB_PLATFORM", "").strip().lower()
    if value:
        return value
    # Inside an OpenShift pod the service environment is always present.
    return "openshift" if os.environ.get("KUBERNETES_SERVICE_HOST") else "lima"


def make_backend(name: Optional[str] = None):
    name = (name or platform_name()).strip().lower()
    if name == "lima":
        return LimaBackend()
    if name in ("openshift", "kubevirt"):
        return KubeVirtBackend()
    raise BackendError(f"Unknown K8S_LAB_PLATFORM {name!r} (use lima or openshift)")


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
        # The cloud-init Secret must exist before the VM is scheduled.
        objects.sort(key=lambda item: 0 if item.get("kind") == "Secret" else 1)
        for obj in objects:
            if obj.get("kind") in (None, ""):
                continue
            self._create_object(obj)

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
