"""Orion-Code TUI — entry point.

Usage:

    orion-code tui                           # runs against http://localhost:8001
    orion-code tui --url http://...          # custom backend URL
    orion-code tui --mock                    # scripted demo, no backend needed
    orion-code tui --repo-root /path/to/repo # sandbox

Composes the shared `harness-tui` shell with:
  * the Orion brand theme (navy + amber, Orion constellation logo),
  * orion-specific status segments (repo, branch),
  * `/sandbox`, `/replay`, `/skill` slash commands,
  * an HTTP transport pointed at the existing FastAPI surface.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Optional

import click
from harness_tui import HarnessApp, ProjectConfig
from harness_tui.auto_test import AutoTestConfig
from harness_tui.commands.registry import register_command
from harness_tui.transport import HTTPTransport, MockTransport, SSETransport

from .tui_theme import orion_theme


# ---------------------------------------------------------------------------
# Project slash commands
# ---------------------------------------------------------------------------


@register_command(
    name="sandbox",
    description="Show the current sandboxed repo root and allowed tools",
    category="Orion",
)
async def cmd_sandbox(app, _: str) -> None:  # type: ignore[no-untyped-def]
    repo = app.cfg.extra_payload.get("repo_root", app.cfg.working_dir)
    app.shell.chat_log.write_system(
        f"sandbox: {repo}\n"
        "  allowed tools: read · grep · write · edit · bash (allowlist)\n"
        "  destructive bash patterns are blocked by hooks"
    )


@register_command(
    name="replay",
    description="Re-run the last trajectory in plan mode (read-only)",
    category="Orion",
)
async def cmd_replay(app, _: str) -> None:  # type: ignore[no-untyped-def]
    if not app._last_trace:
        app.shell.chat_log.write_system("(no prior trajectory to replay)")
        return
    user_turns = [e for e in app._last_trace if e.type == "turn.started"]
    if not user_turns:
        app.shell.chat_log.write_system("(no user turn to replay)")
        return
    last = user_turns[-1].user_text  # type: ignore[attr-defined]
    app.shell.chat_log.write_system(f"replaying in plan mode: {last!r}")
    app.set_mode("plan")
    if app.cfg.transport:
        await app.cfg.transport.submit(last, mode="plan")


@register_command(
    name="skill",
    description="List skills loaded for this orion-code session",
    category="Orion",
)
async def cmd_skill(app, args: str) -> None:  # type: ignore[no-untyped-def]
    if args.strip() != "list":
        app.shell.chat_log.write_system("usage: /skill list")
        return
    # Best-effort: ask the FastAPI surface; otherwise show built-in stubs.
    body = (
        "skills (built-ins):\n"
        "  · plan-and-solve  — typed plan production\n"
        "  · self-refine     — verifier/evaluator loop\n"
        "  · context-trim    — compaction at 75% budget\n"
        "(extend via skills/ folder; loaded automatically.)"
    )
    app.shell.chat_log.write_system(body)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _detect_branch(repo: Path) -> str:
    try:
        out = subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "--abbrev-ref", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out or "—"
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "—"


# ---------------------------------------------------------------------------
# CLI entry
# ---------------------------------------------------------------------------


@click.command()
@click.option("--url", default=None, help="FastAPI backend URL (default http://localhost:8001).")
@click.option("--mock", is_flag=True, help="Use MockTransport (no backend required).")
@click.option(
    "--repo-root",
    type=click.Path(file_okay=False, path_type=Path),
    default=Path.cwd,
    help="Repository root for the sandbox (default: cwd).",
)
@click.option("--model", default=os.environ.get("ORION_MODEL", "auto"), help="Model label.")
@click.option(
    "--theme",
    default=None,
    help="Force a theme (catppuccin-mocha · tokyo-night · dracula · github-light).",
)
@click.option("--serve", is_flag=True,
              help="Run the TUI in a browser via textual-serve.")
@click.option("--port", type=int, default=8001,
              help="Web mode port (with --serve).")
@click.option("--host", default="127.0.0.1",
              help="Web mode host (with --serve).")
@click.option("--http", is_flag=True,
              help="Use the legacy non-streaming HTTPTransport (default: SSE).")
def main(
    url: Optional[str],
    mock: bool,
    repo_root: Path,
    model: str,
    theme: Optional[str],
    serve: bool,
    port: int,
    host: str,
    http: bool,
) -> None:
    """Open the Orion-Code TUI."""
    if serve:
        from harness_tui.serve import serve_app, make_module_command

        flags = []
        if url:
            flags.append(f"--url {url}")
        if mock:
            flags.append("--mock")
        flags.append(f"--repo-root {repo_root}")
        if theme:
            flags.append(f"--theme {theme}")
        serve_app(
            command=make_module_command("orion_code.tui", " ".join(flags)),
            host=host,
            port=port,
            title="orion-code",
        )
        return
    repo_root = repo_root.resolve()
    if mock:
        transport = MockTransport()
    elif http:
        backend = url or os.environ.get("ORION_BACKEND") or "http://localhost:8001"
        transport = HTTPTransport(
            backend,
            endpoints={"run": "/v1/run", "plan": "/v1/plan"},
            extra_payload={"repo_root": str(repo_root)},
        )
    else:
        # Default: SSE daemon-split — real streaming.
        backend = url or os.environ.get("ORION_BACKEND") or "http://localhost:8001"
        transport = SSETransport(
            backend,
            events_endpoint="/v1/events",
            submit_endpoint="/v1/submit",
            extra_payload={"repo_root": str(repo_root)},
        )
    base_theme = orion_theme()
    if theme:
        from harness_tui.themes import get

        base = get(theme)
        # Keep Orion brand fields on top of any user-selected base theme.
        base_theme = base.with_brand(
            name="orion-code",
            primary=base_theme.primary,
            primary_alt=base_theme.primary_alt,
            accent=base_theme.accent,
            ascii_logo=base_theme.ascii_logo,
            spinner_frames=base_theme.spinner_frames,
        )

    # Auto-test loop — runs after every file write. Defaults are conservative;
    # users can flip /test off or override the commands.
    auto_test = AutoTestConfig(
        commands=[
            "ruff check src tests",
            "pytest -x --no-header -q",
        ],
        cwd=repo_root,
        on_failure_resubmit=False,
        timeout=120.0,
        enabled=False,  # opt-in via /test on
    )
    cfg = ProjectConfig(
        name="orion-code",
        description="Autonomous coding agent",
        theme=base_theme,
        transport=transport,
        endpoints={"run": "/v1/run", "plan": "/v1/plan"},
        model=model,
        working_dir=str(repo_root),
        branch=_detect_branch(repo_root),
        extra_payload={"repo_root": str(repo_root)},
        auto_test=auto_test,
    )
    app = HarnessApp(cfg)
    app.run()
    summary = getattr(app, "last_exit_summary", None)
    if summary:
        click.echo(summary.render())


if __name__ == "__main__":  # pragma: no cover
    main()
