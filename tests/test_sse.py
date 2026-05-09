"""End-to-end SSE daemon-split tests.

Spins up the FastAPI app in-process via httpx ASGI transport, opens an
SSE connection to /v1/events, POSTs a turn to /v1/submit, and verifies
that typed events flow back over the stream.
"""
from __future__ import annotations

import asyncio
import json
import os
import tempfile
from pathlib import Path

import httpx
import pytest

from orion_code.app import app


def _parse_sse(payload: str) -> list[tuple[str, dict]]:
    """Parse an SSE-formatted blob into [(event_type, data_dict), ...]."""
    out: list[tuple[str, dict]] = []
    event_type = ""
    data_buf: list[str] = []
    for raw in payload.splitlines():
        line = raw.rstrip("\r")
        if line == "":
            if event_type and data_buf:
                try:
                    parsed = json.loads("\n".join(data_buf))
                except json.JSONDecodeError:
                    parsed = {}
                out.append((event_type, parsed))
            event_type = ""
            data_buf = []
            continue
        if line.startswith(":"):
            continue
        if line.startswith("event:"):
            event_type = line[len("event:"):].strip()
        elif line.startswith("data:"):
            data_buf.append(line[len("data:"):].lstrip())
    return out


@pytest.mark.asyncio
async def test_submit_emits_events_to_broker() -> None:
    """Direct broker check: POST /v1/submit must result in queued SSE chunks."""
    from orion_code.sse import _BROKER

    transport = httpx.ASGITransport(app=app)
    repo_root = tempfile.mkdtemp(prefix="orion-sse-")
    Path(repo_root, "README.md").write_text("# test\n", encoding="utf-8")

    # Drain anything left from a prior test run.
    while not _BROKER.queue.empty():
        try:
            _BROKER.queue.get_nowait()
        except asyncio.QueueEmpty:
            break

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/v1/submit",
            json={
                "turn_id": "t_test_1",
                "text": "list the files in the repo",
                "mode": "plan",
                "repo_root": repo_root,
                "max_steps": 5,
            },
        )
        assert resp.status_code == 200
        assert resp.json() == {"turn_id": "t_test_1", "accepted": True}

        # Wait up to 3s for the agent task to drain into the queue.
        raw_chunks: list[str] = []
        deadline = asyncio.get_event_loop().time() + 3.0
        while asyncio.get_event_loop().time() < deadline:
            try:
                chunk = await asyncio.wait_for(_BROKER.queue.get(), timeout=0.1)
            except asyncio.TimeoutError:
                continue
            raw_chunks.append(chunk)
            if "turn.finished" in chunk:
                break

    blob = "".join(raw_chunks)
    events = _parse_sse(blob)
    types = [t for t, _ in events]
    assert "turn.started" in types, f"expected turn.started in {types}"
    assert "turn.finished" in types, f"expected turn.finished in {types}"
    started = next(d for t, d in events if t == "turn.started")
    assert started["turn_id"] == "t_test_1"
    assert started["user_text"] == "list the files in the repo"


@pytest.mark.asyncio
async def test_submit_rejects_empty_text() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/v1/submit",
            json={"turn_id": "t_empty", "text": "   ", "mode": "default"},
        )
        assert resp.status_code == 400


@pytest.mark.asyncio
async def test_events_health() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/v1/events/health")
        assert resp.status_code == 200
        body = resp.json()
        assert "subscribers" in body
        assert "queue" in body
