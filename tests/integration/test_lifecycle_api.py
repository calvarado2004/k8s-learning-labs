"""Integration tests for FastAPI lifecycle/state routes.

Uses the real FastAPI app but an isolated .state directory, a fake VM state,
and fake seed/start/stop boundaries. No real Lima VM is touched.
"""
from __future__ import annotations

import json
import types

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(server_env):
    with TestClient(server_env.srv.app) as test_client:
        yield test_client


pytestmark = pytest.mark.integration


def test_labs_payload_reports_active_lab_and_running_vm(client, server_env):
    payload = client.get("/api/labs").json()
    assert payload["active"] == "cks"
    assert payload["vmRunning"] is True
    assert payload["vmState"] == "running"
    assert {lab["id"] for lab in payload["labs"]} == {"ckad", "ckadb", "cka", "ckab", "cks", "cksb"}
    active = next(lab for lab in payload["labs"] if lab["active"])
    assert active["id"] == "cks"
    assert active["progress"]["passed"] == 1
    assert active["progress"]["stopped"] is False
    assert active["progress"]["elapsedMs"] == 6_234


def test_stop_freezes_timer_then_activate_resumes_without_reseeding(client, server_env):
    assert client.get("/api/labs/cks/state").json()["elapsedMs"] == 6_234

    stopped = client.post("/api/labs/cks/stop")
    assert stopped.status_code == 200
    body = stopped.json()
    assert body["ok"] is True
    assert body["state"]["stopped"] is True
    assert body["state"]["elapsedMs"] == 6_234
    assert server_env.fake.state == "stopped"
    assert len(server_env.fake.stop_calls) == 1
    assert "stop" in server_env.fake.stop_calls[0]

    # Wall-clock time passing while stopped must not accrue elapsed time.
    server_env.clock["now"] = 25_000
    frozen = client.get("/api/labs/cks/state").json()
    assert frozen["elapsedMs"] == 6_234
    assert frozen["stopped"] is True
    # Progress and flags survive the stop.
    assert frozen["flagged"] == [1]
    assert frozen["results"]["1"]["passed"] is True

    payload = client.get("/api/labs").json()
    assert payload["vmRunning"] is False
    progress = next(lab for lab in payload["labs"] if lab["active"])["progress"]
    assert progress["stopped"] is True
    assert progress["elapsedMs"] == 6_234

    resumed = client.post("/api/labs/cks/activate").json()
    assert resumed["ok"] is True
    assert resumed["resumed"] is True
    assert resumed["already_active"] is False
    assert server_env.fake.starts == 1
    assert server_env.fake.seeds == []  # resuming the same lab must not reseed
    state = server_env.srv.load_state()
    assert state["stopped"] is False
    assert state["runningSince"] == 25_000
    assert state["results"]["1"]["passed"] is True

    server_env.clock["now"] = 26_000
    assert client.get("/api/labs/cks/state").json()["elapsedMs"] == 7_234


def test_manual_vm_start_self_heals_the_stopped_timer(client, server_env):
    client.post("/api/labs/cks/stop")
    assert server_env.fake.state == "stopped"

    # Simulate `./lab.sh up` booting the VM outside the API.
    server_env.fake.state = "running"
    server_env.clock["now"] = 20_000
    payload = client.get("/api/labs").json()
    assert payload["vmRunning"] is True
    assert next(lab for lab in payload["labs"] if lab["active"])["progress"]["stopped"] is False
    state = server_env.srv.load_state()
    assert state["stopped"] is False
    assert state["runningSince"] == 20_000


def test_stopping_an_inactive_lab_is_rejected(client, server_env):
    response = client.post("/api/labs/cka/stop")
    assert response.status_code == 409
    assert "not the active lab" in response.json()["detail"]
    assert server_env.fake.stop_calls == []


def test_stale_stop_is_rejected_after_waiting_on_a_lab_switch(client, server_env, monkeypatch):
    """A Stop validated before a race must re-check once it owns the lock."""
    srv = server_env.srv

    class SwitchOnLock:
        def __enter__(self):
            # Simulate a switch that completed while Stop was waiting for the
            # transition lock.
            srv.set_active_lab("cka")

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(srv, "_transition_lock", SwitchOnLock())
    response = client.post("/api/labs/cks/stop")
    assert response.status_code == 409
    assert server_env.fake.state == "running"
    assert server_env.fake.stop_calls == []


def test_activating_another_lab_while_stopped_boots_then_seeds(client, server_env):
    client.post("/api/labs/cks/stop")
    assert server_env.fake.state == "stopped"

    response = client.post("/api/labs/cka/activate")
    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert server_env.fake.starts == 1
    assert server_env.fake.seeds == ["cka"]
    assert server_env.srv.get_active_lab() == "cka"
    state = server_env.srv.load_state()
    assert state["stopped"] is False
    assert state["results"] == {}


def test_activating_same_running_lab_is_a_noop(client, server_env):
    response = client.post("/api/labs/cks/activate")
    assert response.status_code == 200
    assert response.json()["already_active"] is True
    assert server_env.fake.starts == 0
    assert server_env.fake.seeds == []


def test_stopping_twice_is_idempotent(client, server_env):
    first = client.post("/api/labs/cks/stop")
    second = client.post("/api/labs/cks/stop")
    assert first.status_code == second.status_code == 200
    assert server_env.fake.state == "stopped"
    assert len(server_env.fake.stop_calls) == 1
    assert second.json()["state"]["elapsedMs"] == 6_234


def test_health_short_circuits_when_vm_is_stopped(client, server_env):
    client.post("/api/labs/cks/stop")
    health = client.get("/api/health").json()
    assert health["vm"] == "stopped"
    assert health["cluster"] == "unavailable"
    assert health["nodes"] == []
    assert "stopped" in health["detail"].lower()


def test_destroy_clears_vm_state_and_score_but_keeps_lab_selected(client, server_env):
    assert server_env.srv.STATE_FILE.exists()
    response = client.post("/api/labs/cks/destroy")
    assert response.status_code == 200
    assert response.json()["vmExists"] is False
    assert server_env.fake.exists is False
    assert server_env.fake.state == "absent"
    assert len(server_env.fake.delete_calls) == 1
    assert not server_env.srv.STATE_FILE.exists()
    assert server_env.srv.ACTIVE_FILE.read_text().strip() == "cks"

    payload = client.get("/api/labs").json()
    assert payload["vmExists"] is False
    assert payload["vmState"] == "absent"
    assert payload["active"] == "cks"
    assert not server_env.srv.STATE_FILE.exists()  # viewing the deploy panel must not start a timer


def test_destroyed_lab_can_be_deployed_from_scratch_and_reseeded(client, server_env):
    client.post("/api/labs/cks/destroy")
    response = client.post("/api/labs/cks/activate")
    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert server_env.fake.starts == 1
    assert server_env.fake.seeds == ["cks"]  # a missing VM always gets a fresh seed
    assert server_env.fake.state == "running"
    assert server_env.srv.get_active_lab() == "cks"
    state = server_env.srv.load_state()
    assert state["stopped"] is False
    assert state["results"] == {}


def test_destroyed_lab_can_deploy_a_different_selected_lab(client, server_env):
    client.post("/api/labs/cks/destroy")
    response = client.post("/api/labs/cka/activate")
    assert response.status_code == 200
    assert server_env.fake.seeds == ["cka"]
    assert server_env.srv.get_active_lab() == "cka"


def test_build_progress_is_exposed_without_starting_the_timer(client, server_env):
    srv = server_env.srv
    srv.STATE_FILE.unlink()
    srv.SETUP_FILE.write_text('{"state":"provisioning","step":2,"total":6,'
                              '"title":"Installing Kubernetes 1.37.4","detail":"Installing Calico CNI"}')
    payload = client.get("/api/labs").json()
    assert payload["vmExists"] is True
    assert payload["setup"]["step"] == 2
    assert payload["setup"]["detail"] == "Installing Calico CNI"
    assert not srv.STATE_FILE.exists()
    assert client.get("/api/health").json()["cluster"] == "provisioning"


def test_destroying_an_inactive_lab_is_rejected(client, server_env):
    response = client.post("/api/labs/cka/destroy")
    assert response.status_code == 409
    assert server_env.fake.delete_calls == []
    assert server_env.fake.exists is True


def test_unknown_lab_is_404(client):
    assert client.post("/api/labs/nope/stop").status_code == 404
    assert client.get("/api/labs/nope/scenarios").status_code == 404


def test_openshift_activation_uses_a_heartbeat_stream(client, server_env, monkeypatch):
    """The OpenShift router drops idle POSTs; activation streams whitespace padding."""
    srv = server_env.srv
    monkeypatch.setattr(srv, "get_backend", lambda: types.SimpleNamespace(name="openshift"))

    response = client.post("/api/labs/cka/activate")
    assert response.status_code == 200
    assert response.text.startswith(" ")
    payload = json.loads(response.text)
    assert payload["ok"] is True
    assert server_env.fake.seeds == ["cka"]
    assert srv.get_active_lab() == "cka"
