# Orion-Code Block 02 — Subagent Orchestrator

## Responsibility

Spawn, manage, and merge short-lived subagents that handle work the primary agent would otherwise pollute its context with. The orchestrator enforces context isolation, worktree isolation, bounded step budgets, and structured return contracts.

Reference technique: [`research/harness-engineering/02-subagent-delegation.md`](../../../research/harness-engineering/02-subagent-delegation.md) and [`29-dive-into-claude-code.md`](../../../research/harness-engineering/29-dive-into-claude-code.md).

## Default subagent types

| Type | Tools allowed | Default budget | Worktree? | When used |
|---|---|---|---|---|
| `Explore` | Read, Grep, Glob, WebFetch | 30 steps, 20k tokens | No (read-only) | Codebase orientation, reference finding |
| `Plan` | Read, Grep, Glob + `Write(plans/**)` | 25 steps | No | Generate alternative plan inside Plan Mode |
| `Coder` | Full native toolset + MCP | 60 steps, 80k tokens | Yes | Parallel implementation of independent feature items |
| `Reviewer` | Read, Grep + critique output | 20 steps | No | Pre-evaluator structured code review |
| `Test-Runner` | Bash(allowlist: test runners only) | 15 steps | Uses worktree | Run and report on test suite |
| `Security` | Read, Grep, classifier tools | 25 steps | No | Pre-commit security scan |

Custom types defined as `.orion/agents/<name>.md` with the same YAML frontmatter pattern as Claude Code subagent files.

## Spawn contract

```python
result = orchestrator.spawn(
    type="Explore",
    prompt="Find all middleware involved in session-token validation. "
           "Return call graph with file:line citations. Max 400 words.",
    context_mode="isolated",           # none of parent's transcript
    parent_session_id=session.id,      # for trace linkage
    return_schema=ExploreReturn,       # pydantic-style schema
    step_budget=30,
    cost_cap_usd=0.20,
)
```

`ExploreReturn` example:

```python
class ExploreReturn(BaseModel):
    files: list[FileRef]               # path + optional line range
    call_graph: list[Edge]             # caller → callee edges
    open_questions: list[str]
    summary: str = Field(max_length=2000)
```

Enforcing a schema on returns is how the orchestrator keeps subagents from leaking unbounded text back into the parent.

## Parallel dispatch

```python
results = orchestrator.spawn_parallel([
    {"type": "Coder",  "prompt": ..., "worktree": "wt-a"},
    {"type": "Coder",  "prompt": ..., "worktree": "wt-b"},
    {"type": "Reviewer","prompt": ..., },
], max_concurrent=3)
```

Rules:
- Up to `max_concurrent` (default 3) subagents run concurrently.
- Each writing subagent gets its own worktree.
- Parent agent is blocked only for inline spawns; with `async=True` the orchestrator returns task IDs and the parent continues.

## Merge and conflict resolution

When writing subagents complete, their worktree diffs are merged back to the session's primary worktree by the orchestrator. Merges are attempted in three modes:

1. **Auto-merge.** Non-overlapping file changes merge with a `git` three-way merge. Success → done.
2. **Rebase with conflict markers.** Overlapping changes fail the auto-merge; orchestrator collects conflicts and surfaces them to the parent agent as a structured tool result. The parent must resolve.
3. **Hard-fail.** If conflicts touch > N lines or involve generated files, the orchestrator rejects the merge and asks the parent to re-dispatch with narrower scope.

## Context propagation rules

Default is **isolated** — the subagent sees only its prompt. Optional modes:

- `shared_read`: subagent receives a read-only snapshot of specific memory files named by the parent.
- `shared_plan`: subagent receives the current plan file (common for Coder subagents working on plan items).
- `full_transcript`: rare; used only when Cognition's "share context" argument applies (handoff of a tightly-coupled design decision).

Anthropic's research shows the isolated mode recovers most of the cost savings of subagents; `shared_plan` adds coherence when parallel coders could make conflicting design decisions.

## Budgets and termination

The orchestrator enforces:

- Step budget (per subagent type default; overridable).
- Token budget.
- Cost cap.
- Wall-clock deadline.

On budget exhaustion, the subagent returns a partial result with `status="budget_exhausted"` and whatever structured content it had. The parent decides whether to re-dispatch, split, or skip.

## Failure handling

- Subagent OOMs / crashes: return `status="crashed"`; parent decides.
- Subagent returns malformed JSON (schema violation): orchestrator re-prompts once with a schema-repair instruction; second failure reports crash.
- Subagent loops (same tool call repeatedly): local repeat guard kicks in; if unrecoverable, terminated with `status="stuck"`.

## Anti-patterns this block protects against

- **Free-form return strings.** Forced structured returns per `return_schema`.
- **Fan-out without merge discipline.** Worktrees + explicit merge step.
- **Transitive trust.** A subagent's return is labeled with its provenance; parent cannot confuse subagent output with user input.
- **Over-spawning.** Per-session cap on concurrent subagents (default 6) plus per-minute rate limit prevents runaway nesting.

## Metrics

- `subagent.spawn_count` by type
- `subagent.return_status` (success / budget_exhausted / crashed / stuck)
- `subagent.tokens`, `cost_usd` by type
- `merge.status` distribution
- `merge.conflict_lines` histogram
- `async.inflight_gauge`
