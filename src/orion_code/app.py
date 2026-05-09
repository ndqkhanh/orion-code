"""FastAPI HTTP surface for Orion-Code."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .agent import OrionAgent, RunSummary
from .sse import router as sse_router

app = FastAPI(
    title="Orion-Code",
    description="Autonomous coding agent with Plan Mode and sandboxed tools.",
    version="0.1.0",
)

# Daemon-split SSE: POST /v1/submit + GET /v1/events
app.include_router(sse_router)


class RunRequest(BaseModel):
    task: str = Field(..., description="What Orion should do.")
    repo_root: Optional[str] = Field(
        default=None,
        description="Absolute path to the repo. Defaults to ORION_REPO_ROOT or cwd.",
    )
    mode: str = Field(default="plan", description="'plan' | 'default' | 'acceptEdits' | 'bypass'")
    max_steps: int = Field(default=20, ge=1, le=100)


class RunResponse(BaseModel):
    final_text: str
    steps: int
    tool_calls: int
    blocked_calls: int
    stop_reason: str

    @classmethod
    def from_summary(cls, s: RunSummary) -> "RunResponse":
        return cls(
            final_text=s.final_text,
            steps=s.steps,
            tool_calls=s.tool_calls,
            blocked_calls=s.blocked_calls,
            stop_reason=s.stop_reason,
        )


_MODE_MAP = {
    "plan": "plan",
    "default": "default",
    "acceptEdits": "acceptEdits",
    "bypass": "bypass",
}


def _permission_mode(value: str):
    from harness_core import PermissionMode

    try:
        return PermissionMode(value)
    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail=f"invalid mode {value!r}; expected one of {list(_MODE_MAP)}",
        ) from e


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok", "service": "orion-code"}


@app.post("/v1/run", response_model=RunResponse)
def run(req: RunRequest) -> RunResponse:
    repo_root = req.repo_root or os.environ.get("ORION_REPO_ROOT") or str(Path.cwd())
    try:
        agent = OrionAgent(
            repo_root=repo_root,
            permission_mode=_permission_mode(req.mode),
            max_steps=req.max_steps,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    summary = agent.run(req.task)
    return RunResponse.from_summary(summary)


@app.post("/v1/plan", response_model=RunResponse)
def plan(req: RunRequest) -> RunResponse:
    """Convenience endpoint: force PLAN mode regardless of req.mode."""
    repo_root = req.repo_root or os.environ.get("ORION_REPO_ROOT") or str(Path.cwd())
    try:
        agent = OrionAgent(repo_root=repo_root, max_steps=req.max_steps)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    summary = agent.plan(req.task)
    return RunResponse.from_summary(summary)
