"""Orion-Code skills adapter — binds harness_skills into the Orion runtime.

The adapter consumes Orion's PostToolUse hook events that report failures
(test failures, lint errors, type errors) and feeds them to the shared
``FailureExtractor``. Promoted skills land in ``.orion/skills/``.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from harness_skills import SkillRecord, TrustTier
from harness_skills.extract import ExtractionContext, FailureExtractor
from harness_skills.extract.failure import FailureTrace
from harness_skills.store import SkillBank


@dataclass
class OrionFailureExtractor:
    """Wrap ``FailureExtractor`` with Orion-specific defaults."""

    extractor: FailureExtractor

    @classmethod
    def default(cls) -> OrionFailureExtractor:
        return cls(extractor=FailureExtractor(family="extractor-orion"))

    def from_post_tool_use(self, events: list[dict], session_id: str) -> list[SkillRecord]:
        """Convert PostToolUse hook events into FailureTrace + extract skills.

        Each event should include `tool_name`, `tool_args`, `failure_kind`,
        `diagnostic`. Events without `failure_kind` are filtered out.
        """
        traces = [
            FailureTrace(
                task_id=str(e.get("task_id", e.get("tool_args", {}).get("path", ""))),
                task_description=str(e.get("tool_name", "")),
                failed_output=str(e.get("output", "")),
                diagnostic=str(e.get("failure_kind", "")) + " " + str(e.get("diagnostic", "")),
            )
            for e in events
            if e.get("failure_kind")
        ]
        return self.extractor.extract(traces, context=ExtractionContext(session_id=session_id))


@dataclass
class OrionSkillBank:
    """Project-rooted SkillBank for Orion-Code."""

    bank: SkillBank

    @classmethod
    def at(cls, project_root: Path | str) -> OrionSkillBank:
        return cls(bank=SkillBank(root=Path(project_root) / ".orion" / "skills"))

    def propose(self, record: SkillRecord) -> Path:
        return self.bank.propose(record)

    def promote(self, slug: str) -> SkillRecord:
        # Orion uses T2-AUTO-EXTRACTED as the post-promotion default until
        # the eval gate has run.
        return self.bank.promote(slug, trust_tier=TrustTier.T2_AUTO_EXTRACTED)


__all__ = ["OrionFailureExtractor", "OrionSkillBank"]
