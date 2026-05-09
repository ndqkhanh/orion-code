# Orion-Code — System Design

Operational specification: APIs, schemas, data model, deployment, SLOs. Treats the design as something an engineer would implement, not just read.

## Topology

A single Orion-Code deployment serves one or more developers from a local daemon (per-user) plus an optional shared cloud-runner pool for heavy subagents.

```
┌───────────────────────┐          ┌─────────────────────────┐
│  developer laptop     │          │   shared cloud runners  │
│  ─────────────────    │  ←───→   │   (for subagent pool,   │
│  orion-cli            │          │    test runners,        │
│  orion-daemon         │          │    evaluator model)     │
│  gateway              │          └─────────────────────────┘
│  tool layer (native)  │
│  local MCP servers    │
│  git worktrees        │
│  .orion/ state dir    │
└───────────────────────┘
```

All user interaction is via the local CLI or IDE extension; long-running subagents can optionally live in a cloud pool so a closed laptop doesn't interrupt a multi-hour task.

## Sessions, tasks, plans — the data model

```
Session
  id: uuid
  user: principal
  repo: path
  worktree: path
  created_at, updated_at
  status: active | paused | completed | failed
  permission_mode: plan | default | acceptEdits | bypass
  plan_id: Plan.id | null
  current_task_id: Task.id | null

Plan
  id: uuid
  session_id: Session.id
  content: markdown
  feature_list: [FeatureItem]
  acceptance_criteria: [Criterion]
  approved_by: user | auto
  approved_at: timestamp

FeatureItem
  id: uuid
  title: string
  status: pending | in_progress | completed | blocked
  expected_files: [path]
  dependencies: [FeatureItem.id]
  evidence: {trace_ids, diffs, test_outputs}

Task
  id: uuid
  session_id
  feature_item_id
  status: running | awaiting_review | accepted | rejected
  generator_model, evaluator_model
  step_count, token_cost

Trace
  session_id
  task_id
  steps: [Step]
  artifacts: [Artifact]
```

Every entity has a hash-addressed content representation so cross-channel evidence (trace ↔ git diff ↔ env snapshot) can be cryptographically correlated for the safety monitor.

## Directory layout (on disk, per repo)

```
<repo-root>/
├── CLAUDE.md                     # also read by Claude Code harnesses
├── AGENTS.md                     # OpenClaw-compatible agent spec
├── .orion/
│   ├── config.yaml               # per-repo harness config
│   ├── plans/                    # plan artifacts
│   │   └── <session-id>.md
│   ├── state/                    # session hand-offs
│   │   └── STATE.md
│   ├── memory/                   # long-lived memory files
│   │   ├── MEMORY.md
│   │   ├── feedback_*.md
│   │   └── reference_*.md
│   ├── recent.jsonl              # last-N-turns transcript for resume
│   ├── traces/<session-id>.jsonl # per-session trace
│   └── skills/                   # repo-local skills
└── .orion-ignore                 # like gitignore but for agent reads
```

## Agent Loop public interface

```python
from orion import OrionAgent, Permission

agent = OrionAgent(
    repo=".",
    planner_model="claude-opus-4-7",
    generator_model="claude-sonnet-4-6",
    evaluator_model="gpt-5-verifier",      # different family
    safety_monitor_model="gpt-5-nano",     # continuous sabotage monitor
    permission_mode=Permission.PLAN,
)

result = agent.run(task="Add dark-mode toggle to settings; wire to theme store.",
                   max_steps=80,
                   max_cost_usd=5.0)
```

`result` contains the final trace ID, the committed branch, the plan reference, and the full cost breakdown.

## Tool API (typed, native)

```python
@tool(name="Read")
def read_file(path: str, offset: int = 0, limit: int = 2000) -> str: ...

@tool(name="Grep")
def grep(pattern: str, path: str = ".",
         output_mode: Literal["files_with_matches","content","count"] = "files_with_matches",
         head_limit: int = 250) -> str: ...

@tool(name="Edit")
def edit(file_path: str, old_string: str, new_string: str,
         replace_all: bool = False) -> str: ...
```

Every tool call is wrapped by:

1. `PreToolUse` hooks (permission check, risk classifier).
2. Execution with trace capture.
3. `PostToolUse` hooks (linter, typecheck on edits).
4. Observation reduction (truncate, dedupe) before feeding back to model.

## Subagent dispatch API

```python
finding = agent.spawn_subagent(
    subagent_type="Explore",
    prompt="Locate all middleware involved in session-token validation. "
           "Return call graph with file:line citations. Under 400 words.",
    max_steps=30,
    permission_mode=Permission.PLAN,   # read-only by default for Explore
    context_mode="isolated",            # fresh context; no parent transcript
)
```

Subagents run in a fresh context window, in their own git worktree if they have write access, and return a bounded result contract.

## Evaluator protocol

```json
{
  "plan_id": "uuid",
  "feature_item_id": "uuid",
  "artifact_refs": { "trace_id": "...", "diff_sha": "...", "env_snapshot_id": "..." },
  "objective_checks": {
    "tests_pass": true,
    "typecheck_clean": true,
    "lint_clean": true,
    "plan_files_touched": true
  },
  "subjective_review": {
    "verdict": "accept" | "reject",
    "failures": [
      {"criterion": "...", "evidence": "file.ts:42", "fix_hint": "..."}
    ]
  }
}
```

Safety monitor emits a parallel report; task is blocked from "completed" status unless the safety verdict is clean.

## Deployment modes

### 1. Local-only (default)
- Single binary `orion-daemon` + CLI.
- All models via API.
- Subagents run in-process; worktrees on local disk.
- Best for: individual developers, small teams, sensitive code.

### 2. Local + cloud-runner pool
- Daemon delegates heavy subagents (full test suites, security scans) to a cloud pool.
- Cloud pool is stateless; work contract returned via task ID.
- Best for: heavy parallel workloads; background-continued sessions.

### 3. CI / autonomous
- `--autonomous` flag; no HITL approvals.
- Requires: full sandbox (container, VM), expanded safety monitor cadence, mandatory cross-channel evaluator.
- Best for: overnight runs, batch migration tooling.

## SLOs

| Metric | Target | Rationale |
|---|---|---|
| Plan-Mode latency (empty repo) | p50 < 45s | Human attention doesn't hold past ~1min for planning |
| Task completion (small fix) | p50 < 5 min, p95 < 15 min | Interactive feel |
| Task completion (multi-file feature) | p50 < 45 min | Long tasks still finish within one coffee break |
| Evaluator latency at task end | p50 < 30s | Must not dominate |
| Safety monitor latency per 5-step window | p95 < 3s | Cannot bottleneck main loop |
| Cost per SWE-bench-Verified task | target ≤ median of current leaderboard | Not regressing economics |
| Undetected sabotage @ 1% FPR on LinuxArena | < 10% (design target) | Half the Opus 4.6 baseline |

## Observability and telemetry

- OpenTelemetry spans on every LLM call and tool call, with `gen_ai.*` semantic attributes.
- Per-session trace in `.orion/traces/<id>.jsonl`, append-only.
- Cost attribution: `user_id`, `repo`, `feature_id`, `session_id` on every span.
- Judge score at task end written back to the session record.
- Safety-monitor verdicts logged separately with evidence quotes.

## Security posture

1. **Supply-chain.** Per arXiv:2604.08407, no third-party API routers by default; direct vendor endpoints. Routers allowed only with append-only transparency logs and anomaly screening.
2. **Secret hygiene.** No secrets in prompts. Tools inject credentials per-call with short-lived tokens.
3. **Worktree per session.** Isolated filesystem; destructive ops contained.
4. **PreToolUse Bash classifier.** Hard deny on `rm -rf`, `curl | sh`, known destructive patterns. Unknown commands route to `ask`.
5. **MCP server pinning.** SHA-pinned versions; upgrades require explicit user action.
6. **Safety monitor** runs on a different model family than the generator; LaStraj-style red-team runs weekly against the deployed policy.

## Scaling

- A single daemon handles one developer's sessions; no shared state.
- Cloud-runner pool is horizontally scalable (stateless workers).
- Evaluator and safety-monitor use smaller models to amortize cost; concurrent evaluations are fine (no shared state).
- Memory files live on local disk; no central store.

## Failure handling and recovery

| Failure | Recovery |
|---|---|
| LLM API timeout | Exponential backoff up to 3 retries, then pause session with user prompt |
| Tool timeout | Tool-specific default timeouts; on timeout, observation = structured error; agent replans |
| Hook blocks a call | Error surfaced to model; if the model retries identically, loop-detection injects "you've tried this N times" and forces replan |
| Safety monitor flags sabotage | Session pauses; user notified; trace snapshot preserved; cannot resume without ack |
| Subagent dies mid-run | Orchestrator receives explicit failure; decides retry vs skip; fallback is to continue without that subagent's result |
| Cross-channel evidence disagrees | Task cannot complete; flagged as "ambiguous success"; user must review |

## Roadmap (post-v1)

- Voyager-style skill library persisted across repos.
- Learned risk classifier for Bash (currently rule-based).
- Integrations with pluggable evaluator models.
- Autogenesis-style resource versioning for system prompts and subagent definitions.
- Hyperagents-style meta-learning (research-only for now).

## Anti-scope

- No web scraping for research — that's Atlas-Research.
- No production database mutation — that's Aegis-Ops.
- No voice — that's Harmony-Voice.
- No multi-tenant product orchestration — that's Syndicate.
