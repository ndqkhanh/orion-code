# Orion-Code — Autonomous Coding Agent (MVP)

Walking-skeleton implementation of the [Orion-Code design](architecture.md). Runs a tool-using coding agent against a sandboxed repo path, gated by Plan Mode + permission policy + hook-based destructive-pattern detection.

## What works today

- **Agent loop** — harness_core's `AgentLoop` with 20-step default budget.
- **Typed sandboxed tools** — `read`, `grep`, `write`, `edit`, `bash` (allowlist).
- **Plan Mode** — enforced: no writes allowed, PreToolUse-denied at the harness level.
- **Permission policy** — default denies `rm -rf` / `curl|sh`; extendable per-session.
- **Hook set** — belt-and-braces destructive-bash blocker; post-edit reminder annotation.
- **FastAPI HTTP surface** — `POST /v1/run`, `POST /v1/plan`, `GET /healthz`.
- **MockLLM default** — runs deterministically without API keys; scripted tool-call tests.
- **Real Anthropic LLM** — activated automatically when `ANTHROPIC_API_KEY` is set.

## What is stubbed (honest MVP labels)

- No Verifier/Evaluator pipeline yet — the [design doc](blocks/07-verifier-evaluator.md) describes it; v0.2 will wire it.
- No subagent orchestrator — use the main agent for now.
- No multi-session continuity (`STATE.md`) — single-session only.
- No safety monitor.

See [architecture.md](architecture.md) for the complete design the MVP points toward.

## Run locally

From **this project folder** (`orion-code/`):

```bash
make install            # creates .venv, installs vendored ./harness_core + this project editable
make test               # run tests — mock LLM, no API keys
make run                # http://localhost:8001/docs (uvicorn with --reload)
```

Then in another terminal:

```bash
curl -s http://localhost:8001/healthz | jq

# Run with mock LLM (default — no key needed)
curl -s -X POST http://localhost:8001/v1/run \
  -H 'content-type: application/json' \
  -d '{
        "task": "List Python files in src/",
        "repo_root": "/absolute/path/to/your/repo",
        "mode": "default"
      }' | jq
```

For the real Anthropic LLM, export the key first:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
make run-orion
```

## Run via Docker

From **this project folder** (`orion-code/`):

```bash
make docker-up          # builds + starts on :8001
curl -s http://localhost:8001/healthz
make docker-logs        # tail container logs
make docker-down
```

The Containerfile ([`Containerfile`](Containerfile)) lives inside this project folder alongside a vendored `harness_core/` copy. `docker-compose.yml` uses `context: .` — the build is fully self-contained.

## HTTP API

### `POST /v1/run`

```json
{
  "task": "describe the repo",
  "repo_root": "/abs/path",
  "mode": "plan" | "default" | "acceptEdits" | "bypass",
  "max_steps": 20
}
```

Returns:

```json
{
  "final_text": "...",
  "steps": 3,
  "tool_calls": 1,
  "blocked_calls": 0,
  "stop_reason": "StopReason.END_TURN"
}
```

### `POST /v1/plan`

Same payload, but permission mode is forced to PLAN regardless of request.

### `GET /healthz`

Returns `{"status": "ok", "service": "orion-code"}`.

## Tests

```bash
make test
# or: .venv/bin/python -m pytest tests -v
```

Current status: **23 / 23 tests passing** in ~0.5s.

Test files:

- [`tests/test_tools.py`](tests/test_tools.py) — sandboxed tool behavior (read/grep/edit/write/bash).
- [`tests/test_agent.py`](tests/test_agent.py) — OrionAgent session semantics, Plan Mode enforcement, hook-based destructive bash blocking.
- [`tests/test_app.py`](tests/test_app.py) — FastAPI endpoints with TestClient.

All tests use `MockLLM` — no API keys required.

## Python API

```python
from orion_code import OrionAgent
from harness_core import PermissionMode

agent = OrionAgent(repo_root="./my-repo", permission_mode=PermissionMode.PLAN)
summary = agent.run("list the Python files under src/")

print(summary.final_text)
print(f"steps={summary.steps} tools={summary.tool_calls} blocked={summary.blocked_calls}")
```

## Architecture mapping

| Block | Code |
|---|---|
| [01 Agent Loop](blocks/01-agent-loop.md) | `harness_core.loop.AgentLoop` |
| [03 Plan Mode](blocks/03-plan-mode.md) | `PermissionMode.PLAN` + `harness_core.permissions.resolve_decision` |
| [05 Tool Layer](blocks/05-tool-layer.md) | `orion_code.tools.build_coding_tools` |
| [06 Hooks & Permissions](blocks/06-hooks-permissions.md) | `orion_code.hooks.build_default_hooks` |
| [07 Verifier/Evaluator](blocks/07-verifier-evaluator.md) | **TODO v0.2** |
| [09 Observability](blocks/09-observability.md) | `harness_core.observability.Tracer` |

## Production readiness checklist

- [x] Tests pass deterministically (mock LLM)
- [x] Typed tool schemas (Pydantic validation)
- [x] Permission gates on every tool call
- [x] Hook-based destructive pattern detection
- [x] Dockerfile + healthcheck
- [x] No secrets in code; env-var-driven LLM selection
- [ ] Verifier/evaluator pipeline (design complete; implementation v0.2)
- [ ] Safety monitor (design complete; v0.3)
- [ ] Trace export to OTLP (currently in-memory via `Tracer`)
- [ ] k8s / Helm manifests (out of MVP scope)

## License

MIT

## TUI

A polished terminal interface ships out of the box, powered by the shared
[`harness-tui`](../../packages/harness-tui) package.

```bash
make install     # installs harness-tui editable alongside this project
make tui         # opens the TUI against the running FastAPI backend
make tui-mock    # demo: scripted events, no backend needed
```

Features:

- **Brand theme** with project ASCII logo + spinner pack.
- **Hero sidebar widget**: Sandbox file tree + Aider-style auto-test loop.
- 16 built-in slash commands: `/help`, `/plan`, `/why`, `/cost`, `/recipe`,
  `/test`, `/find`, `/voice`, `/theme`, `/resume`, `/clear`, `/auto`,
  `/default`, `/quit`, `/cost tool`, `/cost agent`.
- Differentiators built in:
  - Stacked context-budget bar (system / files / conversation / output).
  - Latency sparkline with TTFT + inter-token measurements.
  - Per-tool / per-subagent token + cost rollup table.
  - Typed `Plan` editor (reorder + edit before execution).
  - Per-hunk diff approval (`y/n/a/d/q`).
  - Permission gates with blast-radius preview (dry-run output).
  - Auto-test / auto-lint loop (`/test on`).
  - Recipes (Goose-style YAML) under `recipes/`.
  - Transcript search (`Ctrl+F`).
  - Dual-cursor composer (input + agent quick-replies).
  - Voice mode (`F9` push-to-talk; `pip install 'harness-tui[voice]'`).
  - Web mode (`--serve` via `textual-serve`).
  - SSH mode (`--ssh` via `asyncssh`).
- **Visual snapshot tests** in CI — every PR diffs the SVG-rendered TUI.

See [`research/tui-state-of-the-art.md`](../../research/tui-state-of-the-art.md)
and [`research/tui-framework-and-rollout.md`](../../research/tui-framework-and-rollout.md)
for the design.
