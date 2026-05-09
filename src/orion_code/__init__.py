"""Orion-Code: autonomous coding agent harness.

Public API:
    - OrionAgent: session-based coding agent with Plan Mode gate + verifier
    - build_coding_tools: Read/Grep/Edit/Write/Bash-allowlist sandboxed to a repo path
    - build_default_hooks: default hook set (destructive-bash block, etc.)
"""
from __future__ import annotations

from .agent import OrionAgent, RunSummary
from .hooks import build_default_hooks
from .tools import build_coding_tools

__all__ = ["OrionAgent", "RunSummary", "build_coding_tools", "build_default_hooks"]
