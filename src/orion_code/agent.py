"""Orion-Code high-level API: OrionAgent session + Plan Mode gate.

OrionAgent composes harness_core's AgentLoop with Orion-specific tools, hooks,
and plan-first discipline.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from harness_core import (
    AgentLoop,
    LLMProvider,
    LoopResult,
    Message,
    MockLLM,
    PermissionMode,
    PermissionPolicy,
    Tracer,
    get_default_llm,
)

from .hooks import build_default_hooks
from .tools import build_coding_tools

_ORION_SYSTEM_PROMPT = """You are Orion-Code, an autonomous coding agent.

- Read the repo before you write.
- Use exact file paths.
- Before editing a file, verify the change is in the plan.
- Prefer existing utilities over reinventing them.
- Never invoke destructive commands.
"""


@dataclass
class RunSummary:
    """User-facing summary of an Orion-Code run."""

    final_text: str
    steps: int
    tool_calls: int
    blocked_calls: int
    stop_reason: str

    @classmethod
    def from_loop(cls, r: LoopResult) -> "RunSummary":
        return cls(
            final_text=r.final_text,
            steps=r.steps,
            tool_calls=r.tool_calls_count,
            blocked_calls=r.blocked_calls_count,
            stop_reason=r.stop_reason,
        )


class OrionAgent:
    """Session-scoped coding agent bound to a repo root.

    Example
    -------
    >>> from orion_code import OrionAgent
    >>> agent = OrionAgent(repo_root="./some-repo")                   # doctest: +SKIP
    >>> summary = agent.run("list the Python files in src/")          # doctest: +SKIP
    >>> print(summary.final_text)                                     # doctest: +SKIP
    """

    def __init__(
        self,
        repo_root: str | Path,
        *,
        llm: Optional[LLMProvider] = None,
        permission_mode: PermissionMode = PermissionMode.DEFAULT,
        policy: Optional[PermissionPolicy] = None,
        max_steps: int = 20,
    ) -> None:
        self.repo_root = Path(repo_root)
        self.tools = build_coding_tools(self.repo_root)
        self.hooks = build_default_hooks()
        self.tracer = Tracer()
        self.llm: LLMProvider = llm or get_default_llm()
        self.policy = policy or PermissionPolicy(
            deny=["bash(*rm -rf*)", "bash(*curl*sh*)"]
        )
        self.permission_mode = permission_mode
        self.max_steps = max_steps

    def run(
        self, task: str, *, initial_messages: Optional[list[Message]] = None
    ) -> RunSummary:
        loop = AgentLoop(
            llm=self.llm,
            tools=self.tools,
            hooks=self.hooks,
            permission_mode=self.permission_mode,
            policy=self.policy,
            tracer=self.tracer,
            max_steps=self.max_steps,
            system_prompt=_ORION_SYSTEM_PROMPT,
        )
        result = loop.run(task, initial_messages=initial_messages)
        return RunSummary.from_loop(result)

    def plan(self, task: str) -> RunSummary:
        """Run in PLAN mode: only read tools allowed; must end with a plan."""
        loop = AgentLoop(
            llm=self.llm,
            tools=self.tools,
            hooks=self.hooks,
            permission_mode=PermissionMode.PLAN,
            policy=self.policy,
            tracer=self.tracer,
            max_steps=self.max_steps,
            system_prompt=_ORION_SYSTEM_PROMPT
            + "\nYou are in PLAN mode. Do not modify files. Produce a structured plan.",
        )
        result = loop.run(task)
        return RunSummary.from_loop(result)


def build_demo_agent() -> OrionAgent:
    """Convenience factory used by the HTTP layer when ANTHROPIC_API_KEY is unset."""
    llm = MockLLM(
        scripted_outputs=[
            {
                "text": "Reading the README first.",
                "tool_calls": [
                    {
                        "id": "c1",
                        "name": "read",
                        "args": {"path": "README.md", "limit": 100},
                    }
                ],
            },
            "Plan: 1) document findings 2) propose edits 3) await approval.",
        ]
    )
    return OrionAgent(repo_root=Path.cwd(), llm=llm, permission_mode=PermissionMode.PLAN)
