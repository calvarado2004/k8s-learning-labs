"""Fast unit tests for the server's pure state/timer/validator helpers."""
from __future__ import annotations

import json
import types

import pytest

import app.server as srv
from tools import lab_iac


@pytest.mark.unit
def test_elapsed_ms_counts_running_time(monkeypatch):
    monkeypatch.setattr(srv, "now_ms", lambda: 1_200_000)
    assert srv.elapsed_ms({"elapsedMs": 5_000, "runningSince": 1_000_000}) == 205_000


@pytest.mark.unit
def test_elapsed_ms_is_frozen_after_stop():
    state = {"elapsedMs": 6_234, "stopped": True, "runningSince": None}
    assert srv.elapsed_ms(state) == 6_234


@pytest.mark.unit
def test_public_state_exposes_stopped_flag_and_total(monkeypatch):
    monkeypatch.setattr(srv, "now_ms", lambda: 20_000)
    state = {
        "startedAt": 10_000,
        "elapsedMs": 1_234,
        "runningSince": None,
        "paused": False,
        "finished": False,
        "stopped": True,
        "flagged": [2],
        "results": {"2": {"passed": True}},
    }
    public = srv.public_state(state, "cks")
    assert public["lab"] == "cks"
    assert public["total"] == 17
    assert public["elapsedMs"] == 1_234
    assert public["stopped"] is True
    assert public["flagged"] == [2]
    assert public["results"] == {"2": {"passed": True}}


@pytest.mark.unit
def test_default_state_is_a_running_stopped_false_session(monkeypatch):
    monkeypatch.setattr(srv, "now_ms", lambda: 42_000)
    state = srv.default_state()
    assert state["startedAt"] == 42_000
    assert state["runningSince"] == 42_000
    assert state["stopped"] is False
    assert state["paused"] is False
    assert state["finished"] is False
    assert state["results"] == {}


@pytest.mark.unit
def test_parse_validator_uses_last_validator_json_when_logs_precede_it(monkeypatch):
    monkeypatch.setattr(srv, "now_ms", lambda: 123_456)
    stdout = "\n".join([
        "some kubernetes warning",
        json.dumps({"passed": True, "checks": [{"ok": True, "name": "x"}], "summary": "1/1"}),
        "not json",
    ])
    result = srv.parse_validator(stdout, "stderr")
    assert result["passed"] is True
    assert result["summary"] == "1/1"
    assert result["checks"][0]["name"] == "x"
    assert result["checkedAt"] == 123_456


@pytest.mark.unit
def test_parse_validator_returns_readable_failure_for_non_json(monkeypatch):
    monkeypatch.setattr(srv, "now_ms", lambda: 1)
    result = srv.parse_validator("plain traceback", "last stderr line")
    assert result["passed"] is False
    assert result["summary"] == "Could not run the validator"
    assert "last stderr line" in result["checks"][0]["detail"]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (json.dumps({"name": "k8s-learning-lab", "status": "Running"}), "running"),
        (json.dumps([{"name": "k8s-learning-lab", "status": "Stopped"}]), "stopped"),
    ],
)
def test_lima_backend_state_parses_limactl_json(monkeypatch, payload, expected):
    from app import backends

    backend = backends.LimaBackend()
    monkeypatch.setattr(backend, "exists", lambda: True)
    monkeypatch.setattr(backends, "limactl_binary", lambda: "limactl")
    monkeypatch.setattr(backends.subprocess, "run", lambda *args, **kwargs: types.SimpleNamespace(
        returncode=0, stdout=payload, stderr=""))
    assert backend.state() == expected


@pytest.mark.unit
def test_lima_backend_state_is_unknown_when_limactl_fails(monkeypatch):
    from app import backends

    backend = backends.LimaBackend()
    monkeypatch.setattr(backend, "exists", lambda: True)
    monkeypatch.setattr(backends, "limactl_binary", lambda: "limactl")
    monkeypatch.setattr(backends.subprocess, "run",
                        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("offline")))
    assert backend.state() == "unknown"


@pytest.mark.unit
def test_lima_backend_state_is_absent_without_vm(monkeypatch):
    from app import backends

    backend = backends.LimaBackend()
    monkeypatch.setattr(backend, "exists", lambda: False)
    assert backend.state() == "absent"


@pytest.mark.unit
def test_server_maps_cover_every_manifest():
    ids = {path.stem for path in (srv.ROOT / "infra/labs").glob("*.yaml")}
    assert set(srv.LAB_FILES) == ids
    assert set(srv.VALIDATOR_PATHS) == ids
    assert set(srv.SEED_PATHS) == ids
    for lab in ids:
        assert srv.LAB_FILES[lab].exists()
        assert lab_iac.load(lab)["spec"]["seed"]["script"] == srv.SEED_PATHS[lab].removeprefix("/lab/")
