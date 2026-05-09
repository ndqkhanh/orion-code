"""Tests for Orion-Code's sandboxed coding tools."""
from __future__ import annotations

from pathlib import Path

import pytest
from harness_core.messages import ToolCall
from harness_core.tools import ToolRegistry
from orion_code.tools import build_coding_tools


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / "hello.py").write_text("print('hi')\n")
    (tmp_path / "README.md").write_text("# project\n\nabc\n")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "mod.py").write_text("def foo():\n    return 1\n")
    return tmp_path


@pytest.fixture
def registry(repo: Path) -> ToolRegistry:
    return build_coding_tools(repo)


def _call(name: str, **args) -> ToolCall:
    return ToolCall(id="c1", name=name, args=args)


def test_read_tool_returns_file_contents(registry):
    result = registry.execute(_call("read", path="hello.py"))
    assert not result.is_error
    assert "print('hi')" in result.content


def test_read_rejects_path_outside_repo(registry):
    result = registry.execute(_call("read", path="../../etc/passwd"))
    assert result.is_error
    assert "escapes repo root" in result.content


def test_read_returns_404_for_missing_file(registry):
    result = registry.execute(_call("read", path="nope.txt"))
    assert result.is_error
    assert "no such file" in result.content


def test_grep_finds_matches(registry):
    result = registry.execute(_call("grep", pattern=r"def\s+\w+", glob="**/*.py"))
    assert not result.is_error
    assert "src/mod.py" in result.content
    assert "def foo" in result.content


def test_grep_returns_sentinel_when_no_matches(registry):
    result = registry.execute(_call("grep", pattern="will_not_match_xyzzy"))
    assert result.content == "(no matches)"


def test_grep_rejects_bad_regex(registry):
    result = registry.execute(_call("grep", pattern="["))
    assert result.is_error
    assert "bad regex" in result.content


def test_write_creates_new_file(registry, repo):
    result = registry.execute(
        _call("write", path="new.txt", content="hello"),
    )
    assert not result.is_error
    assert (repo / "new.txt").read_text() == "hello"


def test_edit_replaces_first_occurrence(registry, repo):
    result = registry.execute(
        _call("edit", path="README.md", old_string="abc", new_string="xyz"),
    )
    assert not result.is_error
    assert "xyz" in (repo / "README.md").read_text()


def test_edit_errors_when_old_string_missing(registry):
    result = registry.execute(
        _call("edit", path="README.md", old_string="missing", new_string="x"),
    )
    assert result.is_error
    assert "old_string not found" in result.content


def test_edit_ambiguous_match_requires_replace_all(registry, repo):
    (repo / "dup.txt").write_text("a\na\n")
    result = registry.execute(
        _call("edit", path="dup.txt", old_string="a", new_string="b"),
    )
    assert result.is_error
    assert "replace_all" in result.content

    ok = registry.execute(
        _call("edit", path="dup.txt", old_string="a", new_string="b", replace_all=True),
    )
    assert not ok.is_error
    assert (repo / "dup.txt").read_text() == "b\nb\n"


def test_bash_allowlist_accepts_git_status(registry):
    # May or may not be in a git repo; just check the tool's own gate, not exit code.
    result = registry.execute(_call("bash", command="git status"))
    # command ran: not a ToolError-wrapped is_error; exit code doesn't matter
    assert not result.is_error or "exit=" in result.content


def test_bash_rejects_non_allowlisted_command(registry):
    result = registry.execute(_call("bash", command="nmap localhost"))
    assert result.is_error
    assert "not in allowlist" in result.content


def test_bash_denies_destructive_pattern_even_with_allowlisted_prefix(registry):
    result = registry.execute(_call("bash", command="ls && rm -rf /"))
    assert result.is_error
    # Triggers destructive pattern OR non-allowlist (depending on split)
    assert "destructive" in result.content or "not in allowlist" in result.content
