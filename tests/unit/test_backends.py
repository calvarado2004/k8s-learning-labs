"""Unit tests for the Lima / OpenShift KubeVirt backend split."""
from __future__ import annotations

import types

import pytest

from app import backends


@pytest.mark.unit
def test_platform_detection_auto_and_override(monkeypatch):
    monkeypatch.delenv("K8S_LAB_PLATFORM", raising=False)
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    monkeypatch.setattr(backends.sys, "platform", "darwin")
    assert backends.platform_name() == "lima"

    monkeypatch.setenv("KUBERNETES_SERVICE_HOST", "10.0.0.1")
    assert backends.platform_name() == "openshift"

    monkeypatch.setenv("K8S_LAB_PLATFORM", "lima")
    assert backends.platform_name() == "lima"


@pytest.mark.unit
def test_make_backend_accepts_the_platform_aliases():
    assert backends.make_backend("lima").name == "lima"
    assert backends.make_backend("openshift").name == "openshift"
    assert backends.make_backend("kubevirt").name == "openshift"
    assert backends.make_backend("kvm").name == "kvm"
    assert backends.make_backend("libvirt").name == "kvm"
    with pytest.raises(backends.BackendError):
        backends.make_backend("no-such-platform")


@pytest.mark.unit
@pytest.mark.parametrize(
    ("vm", "expected"),
    [
        (None, "absent"),
        ({}, "unknown"),
        ({"status": {"printableStatus": "Running"}}, "running"),
        ({"status": {"printableStatus": "Stopped"}}, "stopped"),
        ({"status": {"printableStatus": "Starting"}}, "starting"),
        ({"status": {"printableStatus": "Provisioning"}}, "provisioning"),
        ({"status": {"printableStatus": "Stopping"}}, "stopping"),
        ({"status": {"printableStatus": "Migrating"}}, "running"),
        ({"status": {"printableStatus": "ErrorUnschedulable"}}, "error"),
    ],
)
def test_kubevirt_state_maps_printable_status(monkeypatch, vm, expected):
    backend = backends.KubeVirtBackend()
    monkeypatch.setattr(backend, "_vm", lambda: vm)
    assert backend.state() == expected


@pytest.mark.unit
def test_existence_uses_the_virtualmachine_object(monkeypatch):
    backend = backends.KubeVirtBackend()
    monkeypatch.setattr(backend, "_vm", lambda: {"kind": "VirtualMachine"})
    assert backend.exists() is True
    monkeypatch.setattr(backend, "_vm", lambda: None)
    assert backend.exists() is False


@pytest.mark.unit
def test_kubevirt_run_uses_ssh_and_sudo(monkeypatch):
    backend = backends.KubeVirtBackend()
    backend.ssh_key = "/tmp/lab-key"
    backend.ssh_host = "vm-ssh.ns.svc"
    backend.ssh_port = 22
    backend.ssh_user = "candidate"
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured.update(kwargs)
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(backends.subprocess, "run", fake_run)
    proc = backend.run(["bash", "-lc", "echo hi there"], timeout=7, sudo=True)
    assert proc.returncode == 0
    cmd = captured["cmd"]
    assert cmd[0] == "ssh"
    assert "-i" in cmd and "/tmp/lab-key" in cmd
    assert cmd[-2] == "candidate@vm-ssh.ns.svc"
    # Arguments are quoted for the remote shell; sudo is prepended.
    assert cmd[-1] == "sudo -n bash -lc 'echo hi there'"
    assert captured["timeout"] == 7


@pytest.mark.unit
def test_kubevirt_terminal_uses_a_tty(monkeypatch):
    backend = backends.KubeVirtBackend()
    backend.ssh_key = "/tmp/lab-key"
    command = backend.terminal_command()
    assert command[0] == "ssh"
    assert "-tt" in command
    assert command[-1] == "bash -l"


@pytest.mark.unit
def test_template_body_substitutes_parameters(monkeypatch, tmp_path):
    key = tmp_path / "id_ed25519"
    key.write_text("private")
    (tmp_path / "id_ed25519.pub").write_text("ssh-ed25519 AAAA test@example\n")
    monkeypatch.delenv("K8S_LAB_STORAGE_CLASS", raising=False)
    monkeypatch.delenv("K8S_LAB_SSH_PUBKEY_FILE", raising=False)

    backend = backends.KubeVirtBackend()
    backend.ssh_key = str(key)
    backend.vm_name = "lab-x"
    backend.namespace = "ns-x"
    backend.repo_url = "https://example.test/repo.git"
    backend.repo_branch = "my-branch"

    params = {item["name"]: item.get("value") for item in backend._template_body()["parameters"]}
    assert params["NAME"] == "lab-x"
    assert params["NAMESPACE"] == "ns-x"
    assert params["SSH_PUBKEY"] == "ssh-ed25519 AAAA test@example"
    assert params["REPO_URL"] == "https://example.test/repo.git"
    assert params["REPO_BRANCH"] == "my-branch"
    assert params["STORAGE_CLASS"] == "px-csi-repl2"

    monkeypatch.setenv("K8S_LAB_STORAGE_CLASS", "fast-storage")
    params = {item["name"]: item.get("value") for item in backend._template_body()["parameters"]}
    assert params["STORAGE_CLASS"] == "fast-storage"


@pytest.mark.unit
def test_novnc_override_avoids_the_api(monkeypatch):
    backend = backends.KubeVirtBackend()
    monkeypatch.setenv("K8S_LAB_NOVNC_URL", "https://desktop.example/vnc.html")
    assert backend.novnc_url() == "https://desktop.example/vnc.html"


@pytest.mark.unit
def test_novnc_discovers_the_route_host(monkeypatch):
    backend = backends.KubeVirtBackend()
    monkeypatch.delenv("K8S_LAB_NOVNC_URL", raising=False)

    class FakeCustom:
        def get_namespaced_custom_object(self, *args, **kwargs):
            return {"spec": {"host": "desktop.example", "tls": {"termination": "edge"}}}

    monkeypatch.setattr(backend, "_clients", lambda: (FakeCustom(), None, None))
    assert backend.novnc_url() == (
        "https://desktop.example/vnc.html?autoconnect=true&resize=remote&reconnect=true"
        "&host=desktop.example&path=ws/novnc"
    )


@pytest.mark.unit
def test_lima_novnc_url_keeps_the_local_tunnel_default(monkeypatch):
    backend = backends.LimaBackend()
    monkeypatch.delenv("K8S_LAB_NOVNC_URL", raising=False)
    monkeypatch.delenv("K8S_LAB_NOVNC_PORT", raising=False)
    assert backend.novnc_url().startswith("http://127.0.0.1:16082/vnc.html")
