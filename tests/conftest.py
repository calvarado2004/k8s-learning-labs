"""Shared pytest setup.

Unit tests do not touch the real state directory. The ``server_env`` fixture
uses ``tmp_path`` plus fake VM lifecycle functions so integration tests can
exercise the FastAPI routes without starting, stopping or seeding the real
Lima VM.
"""
from __future__ import annotations

import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "tools"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


class FakeVM:
    def __init__(self) -> None:
        self.state = "running"
        self.exists = True
        self.starts = 0
        self.seeds: list[str] = []
        self.stop_calls: list[list[str]] = []
        self.delete_calls: list[list[str]] = []

    def stop(self, timeout: int = 300) -> None:
        self.stop_calls.append(["stop"])
        self.state = "stopped"

    def delete(self, timeout: int = 300) -> None:
        self.delete_calls.append(["delete"])
        self.state = "absent"
        self.exists = False

    def start(self) -> None:
        self.starts += 1
        self.exists = True
        self.state = "running"

    def seed(self, lab_id: str) -> subprocess.CompletedProcess:
        self.seeds.append(lab_id)
        return subprocess.CompletedProcess(["seed", lab_id], 0, "seeded\n", "")

    def run(self, cmd, **kwargs):
        if "stop" in cmd:
            self.stop_calls.append(list(cmd))
            self.state = "stopped"
        elif "delete" in cmd:
            self.delete_calls.append(list(cmd))
            self.exists = False
            self.state = "absent"
        else:
            raise AssertionError(f"unexpected subprocess call in isolated test: {cmd!r}")
        return subprocess.CompletedProcess(cmd, 0, "", "")


@pytest.fixture
def server_env(monkeypatch, tmp_path):
    """A real FastAPI app backed by isolated state and a fake VM boundary."""
    import app.server as srv

    clock = {"now": 15_000}
    monkeypatch.setattr(srv, "now_ms", lambda: clock["now"])
    monkeypatch.setattr(srv, "STATE_DIR", tmp_path)
    monkeypatch.setattr(srv, "STATE_FILE", tmp_path / "exam.json")
    monkeypatch.setattr(srv, "ACTIVE_FILE", tmp_path / "active-lab.txt")
    monkeypatch.setattr(srv, "SETUP_FILE", tmp_path / "setup.json")

    srv.ACTIVE_FILE.write_text("cks\n")
    srv.save_state({
        "startedAt": 10_000,
        "elapsedMs": 1_234,
        "runningSince": 10_000,
        "paused": False,
        "finished": False,
        "stopped": False,
        "flagged": [1],
        "results": {"1": {"passed": True, "summary": "1/1 checks passed"}},
    })

    fake = FakeVM()
    monkeypatch.setattr(srv, "vm_state", lambda: fake.state)
    monkeypatch.setattr(srv, "vm_exists", lambda: fake.exists)
    monkeypatch.setattr(srv, "start_vm_and_wait", fake.start)
    monkeypatch.setattr(srv, "run_seed", fake.seed)
    monkeypatch.setattr(srv, "vm_stop", fake.stop)
    monkeypatch.setattr(srv, "vm_delete", fake.delete)
    monkeypatch.setattr(srv, "stop_xfce_tunnel", lambda: None)
    return types.SimpleNamespace(srv=srv, fake=fake, clock=clock, tmp_path=tmp_path)
