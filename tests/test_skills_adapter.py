"""Smoke test — Orion's failure-driven skill extraction wires up correctly."""
from __future__ import annotations

from orion_code.skills_adapter import OrionFailureExtractor, OrionSkillBank


def test_failure_events_become_skills() -> None:
    ext = OrionFailureExtractor.default()
    events = [
        {"tool_name": "edit", "tool_args": {"path": "src/foo.py"},
         "failure_kind": "missing-citation", "diagnostic": "no test exists for foo()"},
        {"tool_name": "edit", "tool_args": {"path": "src/bar.py"},
         "failure_kind": "missing-citation", "diagnostic": "no test exists for bar()"},
    ]
    records = ext.from_post_tool_use(events, session_id="orion-test-1")
    assert len(records) == 1
    assert "missing-citation" in records[0].skill.name


def test_orion_skill_bank_round_trip(tmp_path) -> None:
    bank = OrionSkillBank.at(tmp_path)
    ext = OrionFailureExtractor.default()
    records = ext.from_post_tool_use(
        [{"tool_name": "bash", "tool_args": {"cmd": "rm"},
          "failure_kind": "permission-denied", "diagnostic": "policy denied destructive op"}],
        session_id="orion-test-2",
    )
    cand_path = bank.propose(records[0])
    assert cand_path.exists()
    promoted = bank.promote(records[0].skill.slug())
    assert bank.bank.has(records[0].skill.slug())
    assert promoted.reviewer_verdict == "accept"
