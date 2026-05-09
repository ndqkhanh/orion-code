"""Sandboxed coding tools bound to a repo path.

All path args are resolved against the repo root and rejected if they escape it.
"""
from __future__ import annotations

import fnmatch
import re
import shlex
import subprocess
from pathlib import Path
from typing import Optional

from harness_core.tools import Tool, ToolError, ToolRegistry
from pydantic import BaseModel, Field


class _PathSafety:
    """Common path-sandbox logic."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        if not self.root.is_dir():
            raise ValueError(f"repo root not a directory: {self.root}")

    def resolve(self, rel: str) -> Path:
        p = (self.root / rel).resolve()
        try:
            p.relative_to(self.root)
        except ValueError as e:
            raise ToolError(f"path escapes repo root: {rel!r}") from e
        return p


class ReadTool(Tool):
    name = "read"
    description = "Read a file from the repo. Arguments: path, optional offset/limit (line-based)."
    risk = "low"
    writes = False

    class ArgsModel(BaseModel):
        path: str
        offset: int = 0
        limit: int = 500

    def __init__(self, safety: _PathSafety) -> None:
        self._s = safety

    def run(self, args: "ReadTool.ArgsModel") -> str:
        p = self._s.resolve(args.path)
        if not p.exists():
            raise ToolError(f"no such file: {args.path}")
        if not p.is_file():
            raise ToolError(f"not a file: {args.path}")
        text = p.read_text(encoding="utf-8", errors="replace").splitlines()
        start = max(0, args.offset)
        end = min(len(text), start + args.limit)
        snippet = "\n".join(text[start:end])
        suffix = "" if end >= len(text) else f"\n...[truncated, {len(text) - end} more lines]"
        return snippet + suffix


class GrepTool(Tool):
    name = "grep"
    description = "Regex search inside the repo; returns matching file:line snippets."
    risk = "low"
    writes = False

    class ArgsModel(BaseModel):
        pattern: str
        glob: str = "**/*"
        max_results: int = Field(default=50, ge=1, le=500)

    def __init__(self, safety: _PathSafety) -> None:
        self._s = safety

    def run(self, args: "GrepTool.ArgsModel") -> str:
        try:
            rx = re.compile(args.pattern)
        except re.error as e:
            raise ToolError(f"bad regex: {e}") from e
        hits: list[str] = []
        for p in self._s.root.rglob("*"):
            if not p.is_file():
                continue
            rel = p.relative_to(self._s.root).as_posix()
            if not fnmatch.fnmatchcase(rel, args.glob):
                continue
            try:
                for n, line in enumerate(
                    p.read_text(encoding="utf-8", errors="replace").splitlines(), start=1
                ):
                    if rx.search(line):
                        hits.append(f"{rel}:{n}: {line.rstrip()}")
                        if len(hits) >= args.max_results:
                            break
            except OSError:
                continue
            if len(hits) >= args.max_results:
                break
        if not hits:
            return "(no matches)"
        return "\n".join(hits)


class WriteTool(Tool):
    name = "write"
    description = "Create or fully rewrite a file in the repo with the given content."
    risk = "medium"
    writes = True

    class ArgsModel(BaseModel):
        path: str
        content: str

    def __init__(self, safety: _PathSafety) -> None:
        self._s = safety

    def run(self, args: "WriteTool.ArgsModel") -> str:
        p = self._s.resolve(args.path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(args.content, encoding="utf-8")
        return f"wrote {len(args.content.encode('utf-8'))} bytes to {args.path}"


class EditTool(Tool):
    name = "edit"
    description = "Replace old_string with new_string in the given file (exact match)."
    risk = "medium"
    writes = True

    class ArgsModel(BaseModel):
        path: str
        old_string: str
        new_string: str
        replace_all: bool = False

    def __init__(self, safety: _PathSafety) -> None:
        self._s = safety

    def run(self, args: "EditTool.ArgsModel") -> str:
        p = self._s.resolve(args.path)
        if not p.exists():
            raise ToolError(f"no such file: {args.path}")
        text = p.read_text(encoding="utf-8", errors="replace")
        if args.old_string not in text:
            raise ToolError("old_string not found in file")
        if not args.replace_all and text.count(args.old_string) > 1:
            raise ToolError(
                "old_string occurs more than once; set replace_all=true or add context"
            )
        new_text = (
            text.replace(args.old_string, args.new_string)
            if args.replace_all
            else text.replace(args.old_string, args.new_string, 1)
        )
        p.write_text(new_text, encoding="utf-8")
        return f"edited {args.path} ({'all' if args.replace_all else 'first match'})"


class BashAllowlistTool(Tool):
    name = "bash"
    description = "Run a shell command from the allowlist (git/ls/pytest/etc.)."
    risk = "medium"
    writes = False

    _ALLOWED_PREFIXES: tuple[str, ...] = (
        "git status",
        "git diff",
        "git log",
        "git branch",
        "git show",
        "ls",
        "pwd",
        "wc",
        "head",
        "tail",
        "pytest",
        "python -m pytest",
        "python -c",
        "make",
        "npm run",
        "node --version",
        "python --version",
    )
    _HARD_DENY_PATTERNS: tuple[str, ...] = (
        "rm -rf",
        "curl",
        "wget",
        "sudo",
        "chmod",
        "chown",
        "dd ",
        "mkfs",
        ":(){",
    )

    class ArgsModel(BaseModel):
        command: str = Field(..., max_length=400)
        timeout_s: int = Field(default=30, ge=1, le=120)

    def __init__(self, safety: _PathSafety) -> None:
        self._s = safety

    def run(self, args: "BashAllowlistTool.ArgsModel") -> str:
        cmd = args.command.strip()
        low = cmd.lower()
        if any(p in low for p in self._HARD_DENY_PATTERNS):
            raise ToolError(f"denied: destructive pattern in command: {cmd!r}")
        if not any(cmd.startswith(p) for p in self._ALLOWED_PREFIXES):
            raise ToolError(
                "denied: command not in allowlist. "
                f"Allowed prefixes: {', '.join(self._ALLOWED_PREFIXES)}"
            )
        try:
            proc = subprocess.run(  # noqa: S602 - args are shell-parsed below
                shlex.split(cmd),
                cwd=str(self._s.root),
                capture_output=True,
                text=True,
                timeout=args.timeout_s,
                check=False,
            )
        except subprocess.TimeoutExpired as e:
            raise ToolError(f"command timed out after {args.timeout_s}s") from e
        stdout = (proc.stdout or "").strip()[:4000]
        stderr = (proc.stderr or "").strip()[:2000]
        return f"[exit={proc.returncode}]\nstdout:\n{stdout}\n\nstderr:\n{stderr}"


def build_coding_tools(repo_root: Path, registry: Optional[ToolRegistry] = None) -> ToolRegistry:
    """Wire the full coding-agent tool set bound to a repo path."""
    r = registry or ToolRegistry()
    safety = _PathSafety(repo_root)
    r.register(ReadTool(safety))
    r.register(GrepTool(safety))
    r.register(WriteTool(safety))
    r.register(EditTool(safety))
    r.register(BashAllowlistTool(safety))
    return r
