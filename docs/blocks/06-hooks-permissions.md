# Orion-Code Block 06 — Hooks & Permissions

## Responsibility

Enforce deterministic safety and quality invariants around every tool call. Hooks are *code*, not prompts — they run 100% of the time, not 95% of the time. Permissions decide what runs automatically, what asks, and what is blocked outright.

References: [`05-hooks.md`](../../../research/harness-engineering/05-hooks.md), [`06-permission-modes.md`](../../../research/harness-engineering/06-permission-modes.md), [`44-four-pillars-harness-engineering.md`](../../../research/harness-engineering/44-four-pillars-harness-engineering.md) (deterministic guardrails pillar).

## Permission resolution order

Per tool call:

1. **Hard deny** — tool/args match a deny rule → blocked (always).
2. **PreToolUse hooks** — if any hook returns exit 2 → blocked; structured reason returned to the model.
3. **Mode-aware permission check** — current permission mode + per-tool metadata decides: auto-run, ask, or deny.
4. **Execute.**
5. **PostToolUse hooks** — run after execution; may annotate, may block commit, may trigger `Stop` hooks.

## Default `settings.yaml` structure

```yaml
permissions:
  defaultMode: plan
  allow:
    - "Read(*)"
    - "Grep(*)"
    - "Glob(*)"
    - "Bash(git status:*)"
    - "Bash(git diff:*)"
    - "Bash(npm test:*)"
    - "Bash(pytest:*)"
    - "Bash(tsc --noEmit:*)"
    - "TodoWrite(*)"
    - "spawn_subagent(*)"
  ask:
    - "Bash(git push:*)"
    - "Write(**/.env*)"
    - "Edit(package.json)"
    - "Edit(**/*.prod.*)"
  deny:
    - "Bash(rm -rf:*)"
    - "Bash(curl:*sh:*)"
    - "Bash(wget:*bash:*)"
    - "Bash(sudo:*)"
    - "mcp__production-*__*"

hooks:
  PreToolUse:
    - matcher: "Bash"
      hooks:
        - type: command
          command: .orion/hooks/audit-bash.sh
    - matcher: "Edit|Write"
      hooks:
        - type: command
          command: .orion/hooks/check-plan-drift.sh
  PostToolUse:
    - matcher: "Edit|Write"
      hooks:
        - type: command
          command: .orion/hooks/lint-incremental.sh
        - type: command
          command: .orion/hooks/typecheck-incremental.sh
  Stop:
    - hooks:
        - type: command
          command: .orion/hooks/run-full-tests.sh
  PreCompact:
    - hooks:
        - type: command
          command: .orion/hooks/pin-plan-file.sh
```

Settings cascade: system → user → project → session. Project overrides user unless explicitly marked immutable.

## Hook protocol

A hook receives the tool call / result / session context on stdin as JSON:

```json
{
  "event": "PreToolUse",
  "tool": "Bash",
  "tool_input": { "command": "rm -rf ~/Projects/foo" },
  "session": { "id": "...", "user": "...", "mode": "default" }
}
```

Hook returns:

- **exit 0** — allow; stdout (if any) is appended to the trace as context for the model.
- **exit 2** — block; stderr becomes the reason message given to the model ("Blocked: destructive command pattern").
- **other nonzero** — error; treated as advisory failure; tool proceeds, warning emitted.

Hook timeouts are per-event (default 5s PreToolUse, 60s PostToolUse, 120s Stop). Timed-out hooks are treated as error (not block) to avoid DoS.

## Bash risk classifier (PreToolUse)

```bash
#!/usr/bin/env bash
# audit-bash.sh
input=$(cat)
cmd=$(echo "$input" | jq -r '.tool_input.command // ""')

# Hard deny patterns (never run).
if echo "$cmd" | rg -q '(\brm -rf\b|:\(\)\s*\{\s*:\|:&\s*\};\s*:|\bdd\b.*of=/dev|\bmkfs\b)'; then
  echo "Blocked: destructive command pattern." >&2
  exit 2
fi

# High-risk: ask.
if echo "$cmd" | rg -q '(^|\s)(sudo|chmod|chown|systemctl|kill -9)\b'; then
  echo '{"needs_approval": true, "reason": "privilege/destructive op"}' >&1
  exit 0   # sidechannel; permission layer will ask
fi

exit 0
```

For v1 this is rule-based. Roadmap: learned classifier trained on LinuxArena-style trajectories as an additional layer.

## Plan-drift check (PreToolUse on Edit|Write)

```python
# called with file_path being written
if mode == "default" and plan and plan.files_to_modify:
    if file_path not in plan.expected_paths:
        print(f"::warning:: writing {file_path} not listed in plan. "
              f"Proceed? (emit `plan_drift:ok` in next turn to acknowledge)",
              file=sys.stderr)
        # advisory; does not block, but agent must acknowledge
```

Plan drift warnings are soft; the agent acknowledges and proceeds, but a repeated pattern triggers re-plan.

## Incremental lint/typecheck (PostToolUse)

After every edit:

- Run linter **only on changed files** (via `git diff --name-only HEAD`).
- Run typechecker on changed files (TypeScript's `tsc --noEmit` on a subset is tricky; use `tsc --listFiles` + `tsc --build` with incremental cache).
- Results appended to the model's next turn as advisory.

On clean: a short "lint+types ok" note.
On failure: structured error details (file:line, error code).

Blocks the next `Stop` (can't consider task done while lint/types red).

## Stop hooks — full gate

Before marking a task complete:

1. Run full test suite.
2. Run full lint/type pass.
3. Verify plan-item acceptance criteria each have `[x]`.
4. Verify git state is clean (no uncommitted intended for the feature).
5. Run safety monitor final pass.

Only then may the agent emit `end_turn` with a "task complete" claim.

## Permission UX

Under Default mode, `ask`-category calls trigger a UX prompt:

```
Tool: Bash
Command: git push origin feature/dark-mode
Reason: submitting approved PR per plan item 5.

[1] Approve once
[2] Approve always for this tool/pattern  (saves to settings.local.yaml)
[3] Reject with feedback: _____________
```

Saved approvals live in `settings.local.yaml`, gitignored.

## Anti-pattern prevention

- **Hook cascade** (A triggers B triggers C): the hook system refuses to run a hook recursively within the same tool call.
- **Silent blocks**: every `exit 2` must include a stderr message; otherwise the model retries blindly.
- **Hook that talks to the model too much**: hook stdout is capped at 1 KB; longer output is truncated.
- **Settings drift**: every load emits the resolved `settings` snapshot to the trace with a hash, so you can diff what was effective.

## Metrics

- `permission.decision` histogram (allow / ask / deny)
- `hook.fire_count` and `hook.block_count` by hook
- `hook.latency_ms` p95
- `plan_drift_warning_count`
- `stop_hook_block_count` (tasks blocked from completion)
