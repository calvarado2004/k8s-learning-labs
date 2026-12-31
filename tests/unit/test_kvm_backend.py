"""Unit tests for the local Linux KVM/libvirt backend (no libvirt needed)."""
from __future__ import annotations

import types

import pytest

from app import backends


def _proc(stdout: str = "", returncode: int = 0, stderr: str = ""):
    return types.SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)


@pytest.mark.unit
def test_platform_detection_linux_defaults_to_kvm(monkeypatch):
    monkeypatch.delenv("K8S_LAB_PLATFORM", raising=False)
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    monkeypatch.setattr(backends.sys, "platform", "linux")
    assert backends.platform_name() == "kvm"


@pytest.mark.unit
def test_platform_detection_darwin_is_lima(monkeypatch):
    monkeypatch.delenv("K8S_LAB_PLATFORM", raising=False)
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    monkeypatch.setattr(backends.sys, "platform", "darwin")
    assert backends.platform_name() == "lima"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("domstate", "expected"),
    [
        ("running", "running"),
        ("shut off", "stopped"),
        ("paused", "paused"),
        ("in shutdown", "stopping"),
        ("crashed", "error"),
    ],
)
def test_kvm_state_maps_virsh_domstate(monkeypatch, domstate, expected):
    backend = backends.KvmBackend()
    monkeypatch.setattr(backend, "exists", lambda: True)
    monkeypatch.setattr(backend, "_virsh", lambda *args, **kwargs: _proc(domstate + "\n"))
    assert backend.state() == expected


@pytest.mark.unit
def test_kvm_state_is_absent_without_a_domain(monkeypatch):
    backend = backends.KvmBackend()
    monkeypatch.setattr(backend, "exists", lambda: False)
    assert backend.state() == "absent"


@pytest.mark.unit
def test_kvm_guest_ip_parses_the_dhcp_lease(monkeypatch):
    backend = backends.KvmBackend()
    lease = (
        " Name       MAC address          Protocol     Address\n"
        "-------------------------------------------------------------------------------\n"
        " vnet3      52:54:00:aa:bb:cc    ipv4         192.168.124.37/24\n"
    )
    calls = []

    def fake_virsh(*args, **kwargs):
        calls.append(args)
        return _proc(lease)

    monkeypatch.setattr(backend, "_virsh", fake_virsh)
    assert backend.guest_ip(refresh=True) == "192.168.124.37"
    assert calls[0][:2] == ("domifaddr", backend.vm_name)


@pytest.mark.unit
def test_kvm_guest_ip_returns_none_without_a_lease(monkeypatch):
    backend = backends.KvmBackend()
    monkeypatch.setattr(backend, "_virsh", lambda *a, **k: _proc("no address here"))
    assert backend.guest_ip(refresh=True) is None


@pytest.mark.unit
def test_kvm_domain_xml_uses_the_pool_volumes_and_network():
    backend = backends.KvmBackend()
    xml = backend._domain_xml("52:54:00:6b:38:4c")
    assert "machine='q35'" in xml
    assert "<mac address='52:54:00:6b:38:4c'/>" in xml
    assert f"<source pool='{backend.pool}' volume='{backend.disk_volume}'/>" in xml
    assert f"<source pool='{backend.pool}' volume='{backend.seed_volume}'/>" in xml
    assert f"<source network='{backend.network}'/>" in xml
    assert "dev='vda'" in xml and "bus='virtio'" in xml
    assert "<graphics" not in xml  # the desktop is in-guest XFCE + noVNC


@pytest.mark.unit
def test_kvm_volume_names_are_prefixed_with_the_vm_name():
    backend = backends.KvmBackend()
    assert backend.vm_name in backend.base_volume
    assert backend.vm_name in backend.disk_volume
    assert backend.vm_name in backend.seed_volume
