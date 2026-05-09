---
title: Orion-Code — Skills
description: EvoSkill-style failure-driven skill discovery for the Orion-Code coding agent.
---

# Orion-Code — Skills

Orion-Code's skill layer follows the **EvoSkill** pattern (failure-driven
proposer + Pareto frontier). Skills live in `orion-code/skills/<slug>/SKILL.md`
and are activated as a prompt prefix at session start.

## Corner of the design space

| Axis | Value |
|---|---|
| Feedback signal | Ground-truth (test pass/fail, lint pass/fail) |
| Skill artifact | `SKILL.md` + optional helper scripts |
| Parameter access | Frozen weights |
| Reference paper | [EvoSkill](../../../docs/168-evoskill-coding-agent-skill-discovery.md) |

## Adapter

`orion_code.skills_adapter` provides:

- `OrionFailureExtractor` — wraps `harness_skills.extract.FailureExtractor` and
  reads from Orion's PostToolUse hook stream.
- `OrionSkillBank` — namespaced `harness_skills.store.SkillBank` rooted at
  `<repo>/.orion/skills/`.
- `OrionPromotionGate` — composes EvoSkill's Pareto frontier with the
  project's Plan-Mode discipline (no skill activates if Plan Mode is off
  during evaluation).

## Bright-lines

- `BL-ORION-SKILL-PROMOTE` — held-out eval gate + HITL before active.
- `BL-ORION-SKILL-DESTRUCTIVE` — skills cannot include destructive Bash
  patterns (the existing destructive-bash hook is reapplied to skill text).

## Seed skills

Three hand-authored seed skills ship in `projects/orion-code/skills/`:

- `plan-mode-discipline` — never write before plan approval.
- `destructive-bash-guard` — pattern guards before any `bash` call.
- `test-driven-edit` — write a failing test first, then the edit.

These are tier `T1-HUMAN-AUDITED` and serve as both anchors and
training data for the failure-driven extractor.
