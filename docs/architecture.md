# Orion-Code — Architecture

## What Orion-Code is

Orion-Code is an autonomous coding agent harness designed for **long-horizon software engineering tasks** (multi-file refactors, feature implementation across a codebase, migration projects spanning hours to days). The harness wraps a frontier LLM with the full set of techniques documented in [`research/harness-engineering/`](../../research/harness-engineering/README.md) — but with specific architectural commitments that, in combination, target a measurable improvement over publicly-reported coding-agent baselines.

## Honest baselines we are measuring against

All numbers below are measured by others and cited truthfully.

| Baseline | Benchmark | Reported result |
|---|---|---|
| Claude Sonnet 4.6 | ClawBench (live-web) | 33.3% success (arXiv:2604.08523) |
| Claude Opus 4.6 | LinuxArena — legit + sabotage | ~23% undetected sabotage success at 1% FPR against GPT-5-nano monitor (arXiv:2604.15384) |
| SWE-agent / OpenHands | SWE-bench Verified | public leaderboard; typical top-N scores at 60–75% range as of early 2026 |
| Claude Code (harness-only) | Anthropic internal research task | ~90% improvement for multi-agent vs single-agent (Anthropic engineering) |

## Design targets (hypotheses, not measurements)

With the architecture below we target, under explicit assumptions:

- **SWE-bench Verified:** +5–15 percentage points over the currently-leading single-model harness at similar per-task cost. **Assumption:** context-engineering discipline + verifier gates recover failures currently attributable to `plan-divergence` and `verification-gap` classes from HORIZON.
- **LinuxArena (safety):** <10% undetected sabotage at 1% monitor FPR — half the Opus 4.6 baseline. **Assumption:** trajectory-aware monitor + cross-channel evidence (Claw-Eval style) catches sabotage patterns single-channel monitors miss.
- **Long-horizon (hours/days):** complete the tier of tasks where current single-session agents plateau due to context exhaustion, by using the initializer + coding-agent pattern from Anthropic's "Effective harnesses for long-running agents."

These are **engineering hypotheses**. Realizing them requires building and evaluating. The technique stack below is the path.

## Component diagram

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         Orion-Code Harness                              │
│                                                                         │
│   User ↔ [Gateway] ↔ [Session Manager] ↔ [Agent Loop]                   │
│                                            │                            │
│                                            ▼                            │
│           ┌─────────────────────────────────────────────────┐           │
│           │  Planner  ──▶  Generator  ──▶  Evaluator        │           │
│           │   (Opus)        (Sonnet)       (different-      │           │
│           │                                 family judge)   │           │
│           └─────────────────────────────────────────────────┘           │
│                 │                │                │                     │
│                 ▼                ▼                ▼                     │
│   [Plan File]   [Tool Layer — MCP + Typed]   [Verifier Tools]           │
│                       │                                                 │
│      ┌────────────────┼────────────────┐                                │
│      ▼                ▼                ▼                                │
│   [Subagent       [Context          [Hooks &                            │
│    Orchestrator]   Engine]           Permissions]                       │
│      │                │                │                                │
│      └────────────────┼────────────────┘                                │
│                       ▼                                                 │
│               [Observability]                                           │
│                                                                         │
│   ↕  [Memory Files + Session State on disk + worktree per session]      │
└─────────────────────────────────────────────────────────────────────────┘
```

Every arrow in that diagram is instrumented; every tool call runs through hooks; every write goes through permissions.

## The ten architectural commitments

1. **Three-agent topology by default.** Planner (strong model) → Generator (faster model) → Evaluator (different-family judge). Mirrors Anthropic's long-running harness research. See [blocks/07-verifier-evaluator.md](blocks/07-verifier-evaluator.md).
2. **Plan Mode is the default entry.** No write-capable tools run until a plan file has been approved or explicitly skipped. See [blocks/03-plan-mode.md](blocks/03-plan-mode.md).
3. **Subagents for anything that would dump >5k tokens of observation.** Explore, test-runner, security-reviewer, dependency-analyst are default subagent types. See [blocks/02-subagent-orchestrator.md](blocks/02-subagent-orchestrator.md).
4. **Typed tools, not shell by default.** `Read`, `Grep`, `Edit`, `Write`, `Bash(allowlist)`, plus MCP servers. Free-form shell is a deliberate escalation, gated by permissions. See [blocks/05-tool-layer.md](blocks/05-tool-layer.md).
5. **Five-layer context pipeline.** Live repo context → stable prompt prefix → tiered memory → progressive compaction → offload-to-file. See [blocks/04-context-engine.md](blocks/04-context-engine.md).
6. **Deterministic hooks for invariants.** PostToolUse(Edit|Write) runs incremental lint + typecheck. Stop hooks run the full test suite. PreToolUse(Bash) runs a risk classifier. See [blocks/06-hooks-permissions.md](blocks/06-hooks-permissions.md).
7. **Session continuity from day one.** Initializer agent sets up env; coding agent makes bounded progress; STATE.md is the contract between sessions. See [blocks/08-session-continuity.md](blocks/08-session-continuity.md).
8. **Cross-channel evaluation.** Execution trace + git diff + env snapshot, per Claw-Eval. Agent cannot mark a task complete without all three agreeing. See [blocks/07-verifier-evaluator.md](blocks/07-verifier-evaluator.md).
9. **Worktree isolation for parallel subagents.** Each concurrent subagent gets its own git worktree; merges happen at the orchestrator with explicit conflict resolution.
10. **Observability + cost attribution per-feature.** Every LLM call, every tool call, every hook carries `user_id`, `repo`, `feature`, `plan_id`. See [blocks/09-observability.md](blocks/09-observability.md).

## Data flow for a typical task

1. User submits task to Gateway; Session Manager creates a session with a fresh worktree.
2. Orion-Code enters **Plan Mode**: spawns an Explore subagent, reads relevant files, writes a plan file to `.orion/plans/<id>.md`.
3. User reviews plan; on approval, permission mode switches to Default.
4. Planner emits structured feature list and acceptance criteria.
5. Generator executes plan items:
   - For each item, emits tool calls via the Typed Tool Layer.
   - Hooks run on every mutation; failures block the call and surface a reason message.
   - Observations flowing back >5k tokens get summarized or a subagent is spawned.
6. Evaluator (different family) runs objective checks (tests, typecheck, lint) then subjective ones (plan-item completion rubric).
7. On reject, critique is fed back to Generator; on accept, item is marked complete in the todo scratchpad.
8. When all items pass the Evaluator, the harness runs the **Safety monitor** (LinuxArena-style sabotage detector) before reporting success.
9. STATE.md updated; session commits; done.

## What distinguishes Orion-Code from Claude Code and OpenHands

- **Stronger verification by default.** Most public harnesses use same-family self-critique. Orion mandates a different-family evaluator for the accept/reject decision — addresses the shared-blind-spot failure mode documented in CRITIC and Self-Refine literature.
- **LinuxArena-style safety monitor, not just task scoring.** Sabotage detection runs continuously on every production-facing session.
- **Cross-channel completion criterion.** "The agent says it's done" is not sufficient; trace + diff + env snapshot must agree. Directly applies Claw-Eval's finding that single-channel eval misses 44% of safety violations.
- **Explicit initializer/coder split.** Designed from day one for multi-session work, not retrofitted.

## Non-goals

- Not a general-purpose agent framework — scope is software engineering.
- Not a chat interface — Orion-Code is a harness around coding, not a conversational product.
- Not an MCP replacement — Orion consumes MCP tools; it does not redefine the protocol.
- Not a model — the harness is decoupled from the model family; any frontier tool-use model plugs in.

## Cross-references

- Components documented individually in `blocks/`.
- Trade-offs and rejected alternatives in [architecture-tradeoff.md](architecture-tradeoff.md).
- Interfaces, schemas, deployment in [system-design.md](system-design.md).
- Underlying techniques documented in [`research/harness-engineering/`](../../research/harness-engineering/README.md).

## Status

Design specification, April 2026. Not yet implemented. Target environment: self-hosted on a developer machine with optional cloud-runner subagent pool, model via Anthropic or compatible API.
