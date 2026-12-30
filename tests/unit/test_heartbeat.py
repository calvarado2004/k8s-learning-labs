"""The OpenShift router closes idle POSTs after ~30s; long endpoints stream padding."""
from __future__ import annotations

import json
import time

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.server import _stream_json


@pytest.mark.unit
def test_stream_json_pads_slow_work_with_whitespace():
    test_app = FastAPI()

    @test_app.post("/api/slow")
    def slow():
        return _stream_json(lambda: (time.sleep(0.08), {"ok": True})[1])

    with TestClient(test_app) as client:
        response = client.post("/api/slow")

    assert response.status_code == 200
    assert response.text.startswith(" ")
    assert json.loads(response.text) == {"ok": True}


@pytest.mark.unit
def test_stream_json_reports_an_error_as_a_readable_payload():
    test_app = FastAPI()

    @test_app.post("/api/fail")
    def fail():
        def boom():
            raise HTTPException(status_code=409, detail="not the active lab")
        return _stream_json(boom)

    with TestClient(test_app) as client:
        response = client.post("/api/fail")

    assert response.status_code == 200
    assert json.loads(response.text) == {"ok": False, "detail": "not the active lab"}


@pytest.mark.unit
def test_novnc_upstream_url(monkeypatch):
    from app import server as srv

    monkeypatch.setenv("K8S_LAB_NOVNC_UPSTREAM", "ws://example.test/websockify")
    assert srv.novnc_upstream_url() == "ws://example.test/websockify"

    monkeypatch.delenv("K8S_LAB_NOVNC_UPSTREAM")
    monkeypatch.setenv("K8S_LAB_NAMESPACE", "some-ns")
    assert srv.novnc_upstream_url() == (
        "ws://k8s-learning-lab-novnc.some-ns.svc.cluster.local:6080/websockify"
    )
