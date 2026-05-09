"""HTTP surface tests via FastAPI's TestClient."""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from orion_code.app import app


@pytest.fixture
def client(tmp_path: Path, monkeypatch):
    (tmp_path / "README.md").write_text("# repo\n")
    monkeypatch.setenv("ORION_REPO_ROOT", str(tmp_path))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    return TestClient(app)


def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "orion-code"}


def test_run_with_default_mock_llm(client):
    r = client.post("/v1/run", json={"task": "hello", "mode": "default"})
    assert r.status_code == 200
    body = r.json()
    # Mock LLM with empty script returns 'done' immediately
    assert body["final_text"] == "done"
    assert body["stop_reason"] == "StopReason.END_TURN"


def test_run_invalid_mode_returns_400(client):
    r = client.post("/v1/run", json={"task": "hello", "mode": "nonsense"})
    assert r.status_code == 400


def test_plan_endpoint_runs(client):
    r = client.post("/v1/plan", json={"task": "plan something"})
    assert r.status_code == 200


def test_run_with_nonexistent_repo_returns_400(client, monkeypatch):
    monkeypatch.setenv("ORION_REPO_ROOT", "/absolutely/not/a/dir")
    r = client.post("/v1/run", json={"task": "x"})
    assert r.status_code == 400
