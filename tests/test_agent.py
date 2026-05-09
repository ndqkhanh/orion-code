"""Tests for OrionAgent session behavior."""
from __future__ import annotations

from pathlib import Path

import pytest
from harness_core import MockLLM, PermissionMode
from orion_code.agent import OrionAgent


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / "README.md").write_text("# sample\n")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("x = 1\n")
    return tmp_path


def test_plan_mode_tolerates_write_denied(repo: Path):
    """PLAN mode must deny writes even if the model asks for them."""
    llm = MockLLM(
        scripted_outputs=[
            {
                "text": "attempting to edit",
                "tool_calls": [
                    {
                        "id": "c1",
                        "name": "write",
                        "args": {"path": "x.txt", "content": "x"},
                    }
                ],
            },
            "Plan produced.",
        ]
    )
    agent = OrionAgent(
        repo_root=repo, llm=llm, permission_mode=PermissionMode.PLAN, max_steps=3
    )
    summary = agent.run("attempt write")
    assert summary.blocked_calls >= 1
    assert summary.final_text == "Plan produced."
    # file must NOT have been created
    assert not (repo / "x.txt").exists()


def test_default_mode_reads_then_summarizes(repo: Path):
    llm = MockLLM(
        scripted_outputs=[
            {
                "text": "let me look",
                "tool_calls": [
                    {"id": "c1", "name": "read", "args": {"path": "README.md"}}
                ],
            },
            "README contains '# sample'.",
        ]
    )
    agent = OrionAgent(repo_root=repo, llm=llm, permission_mode=PermissionMode.DEFAULT)
    summary = agent.run("describe the README")
    assert summary.final_text.startswith("README")
    assert summary.tool_calls == 1
    assert summary.blocked_calls == 0


def test_agent_rejects_destructive_bash_via_hook(repo: Path):
    llm = MockLLM(
        scripted_outputs=[
            {
                "text": "",
                "tool_calls": [
                    {"id": "c1", "name": "bash", "args": {"command": "ls; rm -rf /"}}
                ],
            },
            "blocked",
        ]
    )
    # acceptEdits allows bash by default; hook should still catch destructive pattern
    agent = OrionAgent(
        repo_root=repo, llm=llm, permission_mode=PermissionMode.ACCEPT_EDITS
    )
    summary = agent.run("cleanup")
    assert summary.blocked_calls >= 1


def test_plan_method_uses_plan_mode(repo: Path):
    llm = MockLLM(scripted_outputs=["Plan: read then propose."])
    agent = OrionAgent(repo_root=repo, llm=llm)
    summary = agent.plan("draft a plan")
    assert summary.final_text.startswith("Plan")


def test_repo_root_validation():
    with pytest.raises(ValueError, match="not a directory"):
        OrionAgent(repo_root="/path/that/does/not/exist/xyz", llm=MockLLM())
