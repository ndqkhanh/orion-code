"""Default Orion-Code hooks — destructive-bash blocker, edit-logger."""
from __future__ import annotations

from typing import Optional

from harness_core.hooks import Hook, HookDecision, HookEvent, HookRegistry
from harness_core.messages import ToolCall, ToolResult

_DESTRUCTIVE_BASH_PATTERNS: tuple[str, ...] = (
    "rm -rf",
    "curl",
    "wget",
    "dd ",
    "mkfs",
    ":(){",
    "sudo",
)


def _bash_safety_hook(call: ToolCall, _result: Optional[ToolResult]) -> HookDecision:
    """Belt-and-braces defense: block destructive bash patterns even if the tool
    itself mis-allowlists. Runs as a PreToolUse hook on bash only."""
    if call.name != "bash":
        return HookDecision()
    cmd = str(call.args.get("command", "")).lower()
    for pattern in _DESTRUCTIVE_BASH_PATTERNS:
        if pattern in cmd:
            return HookDecision(
                block=True,
                reason=f"destructive pattern detected: {pattern!r}",
            )
    return HookDecision()


def _edit_annotation_hook(call: ToolCall, result: Optional[ToolResult]) -> HookDecision:
    """Post-hook: if an edit/write succeeded, annotate the tool result with a
    'lint+types: run manually' reminder until real incremental checkers are wired."""
    if call.name not in ("edit", "write"):
        return HookDecision()
    if result is None or result.is_error:
        return HookDecision()
    return HookDecision(annotation="remember to run tests before marking task done")


def build_default_hooks() -> HookRegistry:
    """Return a HookRegistry wired with Orion's default safety hooks."""
    hooks = HookRegistry()
    hooks.register(
        Hook(
            name="bash-safety",
            event=HookEvent.PRE_TOOL_USE,
            matcher="bash",
            handler=_bash_safety_hook,
        )
    )
    hooks.register(
        Hook(
            name="edit-reminder",
            event=HookEvent.POST_TOOL_USE,
            matcher="*",
            handler=_edit_annotation_hook,
        )
    )
    return hooks
