"""Unit tests for the golden-image plumbing (no VM / cluster needed)."""
from __future__ import annotations

import types

import pytest

from app import backends


@pytest.mark.unit
def test_kvm_golden_unavailable_without_metadata(tmp_path, monkeypatch):
    backend = backends.KvmBackend()
    backend.golden_meta = tmp_path / "golden.json"
    monkeypatch.setattr(backend, "_volume_exists", lambda name: False)
    assert backend.has_golden() is False
    info = backend.golden_info()
    assert info["available"] is False
    assert info["platform"] == "kvm"


@pytest.mark.unit
def test_kvm_golden_info_reads_metadata(tmp_path, monkeypatch):
    backend = backends.KvmBackend()
    backend.golden_meta = tmp_path / "golden.json"
    backend.golden_meta.write_text('{"k8sVersion": "v1.37.4", "mac": "52:54:00:aa:bb:cc"}')
    monkeypatch.setattr(backend, "_volume_exists", lambda name: True)
    info = backend.golden_info()
    assert info["available"] is True
    assert info["k8sVersion"] == "v1.37.4"


@pytest.mark.unit
def test_lima_golden_unavailable_by_default(tmp_path, monkeypatch):
    backend = backends.LimaBackend()
    monkeypatch.setattr(backend, "_golden_paths",
                        lambda: (tmp_path / "disk", tmp_path / "disk.golden",
                                 tmp_path / "golden.json"))
    assert backend.has_golden() is False
    assert backend.golden_info()["available"] is False


@pytest.mark.unit
def test_kubevirt_golden_info_from_datavolume(monkeypatch):
    backend = backends.KubeVirtBackend()
    monkeypatch.setattr(backend, "_golden_dv", lambda: {
        "status": {"phase": "Succeeded"},
        "metadata": {"annotations": {"k8s-learning-lab/k8s-version": "v1.37.4"}},
    })
    info = backend.golden_info()
    assert info["available"] is True
    assert info["k8sVersion"] == "v1.37.4"


@pytest.mark.unit
def test_kubevirt_golden_not_available_while_cloning(monkeypatch):
    backend = backends.KubeVirtBackend()
    monkeypatch.setattr(backend, "_golden_dv", lambda: {"status": {"phase": "Cloning"}})
    assert backend.has_golden() is False
    assert backend.golden_info()["available"] is False


@pytest.mark.unit
def test_kubevirt_create_vm_swaps_datasource_for_golden_pvc(monkeypatch):
    backend = backends.KubeVirtBackend()
    vm = {
        "kind": "VirtualMachine",
        "apiVersion": "kubevirt.io/v1",
        "metadata": {"name": "k8s-learning-lab"},
        "spec": {
            "dataVolumeTemplates": [{
                "metadata": {"name": "k8s-learning-lab"},
                "spec": {
                    "sourceRef": {"kind": "DataSource", "name": "ubuntu", "namespace": "os-images"},
                    "storage": {"resources": {"requests": {"storage": "30Gi"}}},
                },
            }],
        },
    }
    secret = {"kind": "Secret", "apiVersion": "v1", "metadata": {"name": "cloudinit"}}
    created = []
    monkeypatch.setattr(backend, "_process_template", lambda: [vm, secret])
    monkeypatch.setattr(backend, "has_golden", lambda: True)
    monkeypatch.setattr(backend, "_create_object", lambda obj: created.append(obj))
    backend.create_vm()
    dv_spec = vm["spec"]["dataVolumeTemplates"][0]["spec"]
    assert "sourceRef" not in dv_spec
    assert dv_spec["source"]["pvc"]["name"] == backend.golden_name
    assert dv_spec["storage"]["resources"]["requests"]["storage"] == "30Gi"
    # The cloud-init Secret is still created first.
    assert created[0]["kind"] == "Secret"


@pytest.mark.unit
def test_kubevirt_create_vm_keeps_ubuntu_source_without_golden(monkeypatch):
    backend = backends.KubeVirtBackend()
    vm = {
        "kind": "VirtualMachine", "apiVersion": "kubevirt.io/v1",
        "metadata": {"name": "k8s-learning-lab"},
        "spec": {"dataVolumeTemplates": [{"spec": {
            "sourceRef": {"kind": "DataSource", "name": "ubuntu", "namespace": "os-images"}}}]},
    }
    monkeypatch.setattr(backend, "_process_template", lambda: [vm])
    monkeypatch.setattr(backend, "has_golden", lambda: False)
    monkeypatch.setattr(backend, "_create_object", lambda obj: None)
    backend.create_vm()
    assert vm["spec"]["dataVolumeTemplates"][0]["spec"]["sourceRef"]["name"] == "ubuntu"
