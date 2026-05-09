# Orion-Code Block 08 — Session Continuity

## Responsibility

Enable a task to span multiple sessions — across laptops, across days, across context-window limits — without losing ground. Implements Anthropic's initializer + coding-agent split, with STATE.md as the durable contract.

References: [`10-multi-session-continuity.md`](../../../research/harness-engineering/10-multi-session-continuity.md).

## Two-role split

### Initializer (runs once per task)

Responsibilities:
- Ensure the session's worktree exists and is clean.
- Ensure build deps are installed.
- Load any memory files needed for context.
- Decompose the task into a roadmap (feature items).
- Write the initial STATE.md.
- Exit.

Runs the first time a task is created; never re-runs unless the user explicitly asks. Skipping the initializer means starting with stale or missing scaffolding.

### Coding agent (runs every session after the first)

Responsibilities on start-up:
1. Read STATE.md to discover: current progress, next item, environment invariants, blockers.
2. Read `.orion/recent.jsonl` for the last few turns of context (format inertia).
3. Confirm invariants still hold (branch is still as expected; tests baseline still valid).
4. Pick up the next work item.

On exit (every session):
1. Commit progress to the session's branch.
2. Update STATE.md (what was done, what's next, any new blockers/decisions).
3. Write `.orion/recent.jsonl` with the last turns.
4. Clean up the worktree to a mergeable state (no conflict markers, no WIP files).

## STATE.md schema

```markdown
# STATE — <task title>
<!-- machine-parseable frontmatter above the first heading -->
---
task_id: f1b2...
created: 2026-04-20T09:12:00Z
updated: 2026-04-21T16:48:00Z
sessions_run: 3
repo: /path
branch: feature/dark-mode
status: in_progress            # draft | in_progress | awaiting_review | blocked | done
---

## Objective
Add a dark-mode toggle to /settings, wire to the theme store, persist across reload.

## Roadmap (5/8 items complete)
- [x] Item 1 — Create ThemeToggle component
- [x] Item 2 — Add CSS variables for dark palette
- [x] Item 3 — Wire toggle to useSettings
- [x] Item 4 — Integrate with Header
- [x] Item 5 — Storybook decorator update
- [ ] Item 6 — Persist across reload (← NEXT)
- [ ] Item 7 — System-preference default
- [ ] Item 8 — Accessibility audit

## Environment invariants
- Node 20 LTS; pnpm 9; tests via `pnpm test`
- Mypy/TSC strict; ruff clean
- Branch must end each session clean (no WIP commits)

## Decisions (source of truth)
- Using CSS custom properties not Tailwind dark: — step 4, session 1
- Storage key `ui.theme` — session 1
- Defer system-preference until after Item 6 — session 2

## Open blockers
- Item 7 needs design sign-off on "Auto (System)" copy — pinged design 2026-04-21

## Last session summary (auto-generated)
- session 3, 2026-04-21 14:30–16:48
- items completed: 5
- files touched: src/storybook/preview.ts; src/settings/ThemeToggle.stories.tsx
- tests: pnpm test — 312 pass, 0 fail
- cost: $1.87, steps: 58
```

## Per-session invariants

Before starting a session the coding agent verifies:

- `git status` clean on the session branch.
- Expected files from STATE.md exist.
- Test baseline still green.

If any check fails, the session enters **recovery mode**: first few steps are devoted to restoring the invariant (checkout, deps install, re-apply a lost edit) before touching the next item.

## Worktree discipline

- Each task has a dedicated git worktree (e.g., `~/.orion/worktrees/<task-id>/`).
- Multi-agent work (parallel coder subagents) uses sub-worktrees; orchestrator merges per [block 02](02-subagent-orchestrator.md).
- Worktrees are GC-ed after task `done` + 7 days (configurable) or on explicit cleanup.

## Commit cadence

- After every successful feature item: one commit, with subject `<task-id>: <item title>` and body referencing the plan item.
- No squash mid-task — the commit history is the auditable record of progress.
- On task completion, the user decides squash strategy.

## Handling crashed sessions

If a session terminates unexpectedly (OOM, power, crash):

1. On next start, the agent detects `status=in_progress` but `updated` is stale.
2. Reads the repo's current state + `.orion/recent.jsonl` to reconstruct where it likely was.
3. Runs a *recovery pass* — verify invariants, catch STATE.md up to reality, resume.
4. Emits `recovery` spans so the user can review what was inferred.

## Cross-laptop continuity

STATE.md + commit history are in git, so the state is naturally sync-able via `git push`. On a second machine:
1. `git pull` the task branch.
2. Read STATE.md.
3. Resume.

`.orion/recent.jsonl` and the artifact cache are not committed — they're resumption nice-to-haves, not contract.

## Failure modes and defenses

| Mode | Defense |
|---|---|
| STATE.md drifts from reality | Recovery pass reconciles; regenerate from repo scan if needed |
| Unbounded task sprawl | Cap feature items at N (default 12); at N+1, re-plan |
| Stale invariants | Pre-session check list; failed check → recovery mode |
| Lost work on crash | Frequent commit cadence; `.orion/recent.jsonl` buffered per turn |
| Conflicting concurrent sessions on same task | Lock file in `.orion/locks/<task-id>`; second instance enters read-only or errors |
| User manually edits STATE.md incorrectly | Schema validation on load; refuse with structured error |

## Metrics

- `session.start_count`, `session.complete_count`, `session.crash_count`
- `session.length_minutes` histogram
- `recovery_pass_fired_count`
- `state_md_drift_warnings`
- Task-level: sessions-to-completion, items-per-session
