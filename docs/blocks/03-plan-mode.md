# Orion-Code Block 03 — Plan Mode

## Responsibility

Gate every non-trivial task behind a read-only planning phase that produces an approved plan file before any mutation. Plan Mode is the single most cost-effective intervention against wasted edits and misread intent.

Reference: [`research/harness-engineering/03-plan-mode.md`](../../../research/harness-engineering/03-plan-mode.md).

## State machine

```
       ┌────────────────────────────────────────────────┐
       ▼                                                │
   [ PLAN ]  ── plan written ──►  [ AWAITING_REVIEW ]   │
       │                                │               │
       │                                │ approved      │ rejected
       │                                ▼               │
       │                           [ DEFAULT ]    ──────┘
       │                                │
       │                                │ elevate
       │                                ▼
       │                          [ ACCEPT_EDITS ]
       │                                │
       ▼                                ▼
   [ BYPASS ] (sandboxed only, explicit opt-in)
```

Transitions:
- **PLAN → AWAITING_REVIEW:** the agent calls `ExitPlanMode` with a path to the plan file.
- **AWAITING_REVIEW → DEFAULT:** user approves (or `--auto-approve` for unattended runs).
- **AWAITING_REVIEW → PLAN:** user rejects with feedback; plan is updated.
- **DEFAULT → ACCEPT_EDITS:** user elevates; edits auto-run, Bash still asks.
- Any state → **BYPASS**: sandboxed, non-interactive runs only.

## Permission surface in PLAN

Allowed: `Read`, `Grep`, `Glob`, `WebFetch`, `spawn_subagent(Explore|Plan)`, `Write(.orion/plans/**)` (the plan file is the *only* writable path).

Denied: everything else. Specifically `Edit`, `Write(*)`, `Bash` (except allowlisted read-only commands like `git status`, `git log`, `ls`).

## Plan file template

```markdown
# Plan: <one-line title>

## Context
<Why this change exists. Problem. Stakes.>

## Scope & decisions (confirmed)
- decision 1
- decision 2
- out of scope: X, Y

## Approach
<One recommended approach. Not alternatives (those live in ADRs).>

## Files to modify
- `path/to/file.ts:42-60` — change X because Y
- `path/to/test.ts` — add test for Z

## Reused components
- `lib/foo()` at `src/lib/foo.ts:12`
- Existing util `bar` in `src/utils/bar.ts`

## Acceptance criteria
- [ ] `npm test` green
- [ ] `npm run typecheck` clean
- [ ] New behavior demoable at `/settings` toggle
- [ ] PR < 400 lines changed

## Non-goals
- Not touching auth.
- Not refactoring error handling.

## Verification
- Unit: `npm test -- theme.test`
- Manual: open /settings, toggle, confirm theme switch persisted after refresh
- Regression: ensure `useSettings` tests still pass

## Risk
- If theme store clashes with existing one, rollback via branch `main`.
- DB migration? none.
```

The template is strict: each heading is required. An empty section is explicit.

## Agent prompts in Plan Mode

System prompt additions:
- "You are in PLAN mode. You cannot modify files except the plan file at `.orion/plans/<id>.md`."
- "Before writing the plan, you must have read at least K files or run at least M searches."
- "Your plan must cite `file:line` for every `Files to modify` entry."
- "Keep the plan under 800 words. Terseness is a feature."

## Enforcement

- Plan Mode is enforced by [block 06 — hooks & permissions](06-hooks-permissions.md), not by prompts alone.
- The system prompt reminds the model, but a `PreToolUse` rule denies all write-capable tool calls regardless of the model's intent.
- Attempts to write outside the plan file surface as "blocked by permission policy" in the transcript.

## Minimum-exploration discipline

The agent cannot call `ExitPlanMode` until:
- `files_read_count >= 3` (tunable)
- OR `grep_calls >= 2`
- OR a subagent has returned an Explore result

This prevents "planning from vibes" — the model producing a plan with no empirical basis. Configurable per repo.

## Review UX

When the agent calls `ExitPlanMode`, the harness:
1. Renders the plan as a diff (vs. any prior plan).
2. Surfaces each `Files to modify` entry with a quick file preview.
3. Offers: **Approve**, **Approve + elevate to acceptEdits**, **Request changes** (free text), **Cancel**.

Plan file is version-controlled under `.orion/plans/`; reviewer can comment inline. User decisions are logged with actor, timestamp, and free-text reason.

## Failure modes the block defends against

| Mode | Defense |
|---|---|
| Plan from vibes | Minimum-exploration counter |
| Plan inflation | Word cap + template compliance check |
| Execution drift from plan | Every file edit is checked against the plan's Files-to-modify list; deviations surface as a warning |
| Approval fatigue | Trivial tasks bypass with `--no-plan`; approved once, plan can be "elevated" to Accept-Edits |
| Plan forgotten after compaction | Plan file is a pinned context entry; compaction never drops it |

## When Plan Mode is skipped

- Explicit `--no-plan` flag (with a confirmation that the task is trivial).
- Reopening a session whose plan is already approved and in progress — no re-approval required.
- Unattended CI mode with a pre-supplied plan file.

## Metrics

- `plan_mode.enter_count`, `plan_mode.exit_count`
- `plan_mode.rejected_count` and average rejection-to-approval rounds
- `plan_mode.exploration_steps` histogram (ensuring minimum is realistic)
- `plan_drift_warning` count (edits outside plan's Files-to-modify)
