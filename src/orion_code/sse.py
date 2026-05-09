"""Server-Sent Events (SSE) endpoints for the Orion-Code daemon split.

Wire shape (consumed by `harness_tui.transport.SSETransport`):

    POST /v1/submit  → schedules a turn; returns immediately with the turn_id.
    GET  /v1/events  → SSE stream of typed events for the active session.

The agent loop runs in a background task; per-step events flow through a
single in-process `EventBroker` and out through the SSE response. For
now the broker is process-global (single TUI client at a time); later
versions can key brokers by session_id.

Events emitted (matching `harness_tui.events`):
  · turn.started
  · tool.started / tool.finished  (synthesized from RunSummary tool list)
  · text.delta                    (chunked from the final_text)
  · context.budget                (one snapshot per turn)
  · turn.finished
"""
from __future__ import annotations

import asyncio
import json
import os
import time
import uuid
from pathlib import Path
from typing import Any, AsyncIterator, Dict, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .agent import OrionAgent

router = APIRouter()


class EventBroker:
    """In-process queue of SSE-formatted strings.

    On Python 3.9 `asyncio.Queue()` binds to the active event loop at
    construction time, which breaks any code path that crosses loop
    boundaries (notably tests that run in a fresh loop). We defer queue
    creation to first access so the queue always belongs to the current
    running loop, and we re-create it if the bound loop has closed.
    """

    def __init__(self) -> None:
        self._queue: Optional[asyncio.Queue] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self.subscribers = 0

    def _q(self) -> asyncio.Queue:
        running = asyncio.get_event_loop()
        if self._queue is None or self._loop is not running:
            self._queue = asyncio.Queue()
            self._loop = running
        return self._queue

    @property
    def queue(self) -> asyncio.Queue:
        return self._q()

    async def emit(self, event_type: str, data: Dict[str, Any]) -> None:
        body = json.dumps(data, default=str, ensure_ascii=False)
        await self._q().put(f"event: {event_type}\ndata: {body}\n\n")

    async def keepalive(self) -> None:
        await self._q().put(": keepalive\n\n")

    async def stream(self) -> AsyncIterator[str]:
        self.subscribers += 1
        try:
            yield ": connected\n\n"
            while True:
                try:
                    chunk = await asyncio.wait_for(self._q().get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                if chunk is None:
                    return
                yield chunk
        finally:
            self.subscribers -= 1


# Process-global broker. Single concurrent TUI session is the v0 contract.
_BROKER = EventBroker()


class SubmitRequest(BaseModel):
    turn_id: str = Field(...,
                         description="Client-supplied turn id (echoed in events).")
    text: str = Field(..., description="User text to dispatch into the agent.")
    mode: str = Field(default="default",
                      description="plan | default | acceptEdits | bypass")
    repo_root: Optional[str] = None
    max_steps: int = Field(default=20, ge=1, le=100)


class SubmitResponse(BaseModel):
    turn_id: str
    accepted: bool = True


def _chunk(text: str, size: int = 64) -> list[str]:
    if not text:
        return [""]
    return [text[i:i + size] for i in range(0, len(text), size)]


async def _run_turn(req: SubmitRequest) -> None:
    """Run the agent loop in a worker thread and emit events to the broker."""
    turn_id = req.turn_id
    started = time.monotonic()
    repo_root = req.repo_root or os.environ.get("ORION_REPO_ROOT") or str(Path.cwd())

    await _BROKER.emit("turn.started", {
        "turn_id": turn_id,
        "user_text": req.text,
    })

    try:
        from harness_core import PermissionMode

        agent = OrionAgent(
            repo_root=repo_root,
            permission_mode=PermissionMode(req.mode if req.mode != "plan" else "plan"),
            max_steps=req.max_steps,
        )
    except (ValueError, FileNotFoundError) as exc:
        call_id = f"c_{uuid.uuid4().hex[:6]}"
        await _BROKER.emit("tool.started", {
            "turn_id": turn_id, "call_id": call_id,
            "name": "orion.bootstrap", "input": {"repo_root": repo_root},
        })
        await _BROKER.emit("tool.finished", {
            "call_id": call_id, "status": "error",
            "output": {"error": str(exc)},
            "duration_ms": int((time.monotonic() - started) * 1000),
        })
        await _BROKER.emit("turn.finished", {
            "turn_id": turn_id, "stop_reason": "error",
        })
        return

    # The agent loop is synchronous; run it in a thread so the SSE writer
    # remains responsive to keepalives.
    loop = asyncio.get_running_loop()
    try:
        summary = await loop.run_in_executor(None, agent.run, req.text)
    except Exception as exc:  # pragma: no cover — defensive
        await _BROKER.emit("turn.finished", {
            "turn_id": turn_id, "stop_reason": "error",
            "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0,
        })
        return

    # Synthesize a single high-level "tool" event covering aggregate work.
    if summary.tool_calls:
        call_id = f"c_{uuid.uuid4().hex[:6]}"
        await _BROKER.emit("tool.started", {
            "turn_id": turn_id, "call_id": call_id,
            "name": "agent.loop",
            "input": {"steps": summary.steps, "task": req.text[:120]},
        })
        await _BROKER.emit("tool.finished", {
            "call_id": call_id,
            "status": "ok" if summary.blocked_calls == 0 else "denied",
            "output": {
                "steps": summary.steps,
                "tool_calls": summary.tool_calls,
                "blocked_calls": summary.blocked_calls,
                "stop_reason": summary.stop_reason,
            },
            "duration_ms": int((time.monotonic() - started) * 1000),
            "tokens_in": 0,
            "tokens_out": 0,
        })

    # Stream the final text in chunks so the chat surface feels live.
    for piece in _chunk(summary.final_text or "", size=64):
        await _BROKER.emit("text.delta", {"turn_id": turn_id, "text": piece})
        await asyncio.sleep(0.02)

    # Context budget — placeholder until harness_core exports tokens.
    await _BROKER.emit("context.budget", {
        "used": max(1, len(req.text) + len(summary.final_text or "") // 2),
        "max": 200_000,
        "system": 600,
        "files": 1_400,
        "conversation": max(0, len(req.text) // 4),
        "output": max(0, len(summary.final_text or "") // 4),
    })

    await _BROKER.emit("turn.finished", {
        "turn_id": turn_id,
        "tokens_in": 0,
        "tokens_out": 0,
        "cost_usd": 0.0,
        "stop_reason": str(summary.stop_reason),
    })


@router.post("/v1/submit", response_model=SubmitResponse)
async def submit(req: SubmitRequest) -> SubmitResponse:
    """Schedule a turn. Events flow on the GET /v1/events SSE stream."""
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="empty text")
    asyncio.create_task(_run_turn(req))
    return SubmitResponse(turn_id=req.turn_id)


@router.get("/v1/events")
async def events() -> StreamingResponse:
    """Server-Sent Events stream of typed events for the active session."""
    return StreamingResponse(
        _BROKER.stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # disable proxy buffering
        },
    )


@router.get("/v1/events/health")
async def events_health() -> dict[str, Any]:
    return {"subscribers": _BROKER.subscribers, "queue": _BROKER.queue.qsize()}
