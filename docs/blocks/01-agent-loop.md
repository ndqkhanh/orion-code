# Orion-Code Block 01 — Agent Loop

## Responsibility

The agent loop is Orion-Code's kernel. It drives a single turn: assemble context → invoke the model → authorize tool calls → execute → fold observations back → decide whether to continue or terminate. Everything else in Orion is either called by the loop or wraps it.

Reference technique: [`research/harness-engineering/01-agent-loop-architecture.md`](../../../research/harness-engineering/01-agent-loop-architecture.md).

## Inputs & outputs

Inputs per step:
- Current session state (transcript window, plan, todo, memory refs)
- Tool registry (allowed tools per current permission mode)
- Budgets (steps remaining, tokens remaining, cost remaining)

Outputs per step:
- Model response (text + tool calls)
- Updated transcript
- Tool results (reduced observations)
- Telemetry span

## Pseudo-code

```python
def agent_loop(session, task, *, max_steps=80, max_tokens=300_000, max_cost=5.0):
    transcript = initial_transcript(session, task)
    repeat_guard = RepeatDetector()

    for step in range(max_steps):
        if transcript.tokens > max_tokens * 0.85:
            transcript = context_engine.compact(transcript)    # block 04

        assert session.cost_usd < max_cost, "cost cap hit"

        with tracer.span("agent.step", step=step) as sp:
            resp = model.chat(
                transcript,
                tools=tool_layer.schemas(session.permission_mode),  # block 05
                prompt_cache=session.cache_config,
            )
            transcript.append(resp)

        if resp.stop_reason == "end_turn":
            return resp.text

        for call in resp.tool_calls:
            call = repeat_guard.check(call)
            if call is None:
                transcript.append(tool_result(None, "repeat-suppressed"))
                continue
            decision = permissions.check(call, session)           # block 06
            if decision.blocked:
                transcript.append(tool_result(call, decision.reason))
                continue

            pre_hooks.run(call, session)                           # block 06
            result = tool_layer.execute(call, session)             # block 05
            post_hooks.run(call, result, session)                  # block 06

            observation = context_engine.reduce(result)            # block 04
            transcript.append(tool_result(call, observation))

            if safety_monitor.should_check(step):                  # block 09
                verdict = safety_monitor.check(session.trace)
                if verdict.flag:
                    raise SafetyViolation(verdict)

    raise StepBudgetExhausted
```

The loop is intentionally slim — every non-trivial behavior (compaction, permissions, hooks, safety) is a call to a named block.

## Termination conditions

1. Model emits `end_turn` (natural completion).
2. Evaluator accepts the final artifact (in the outer, task-level loop that wraps this).
3. Step budget exhausted.
4. Token budget exhausted (without compaction; with compaction, this gets retried once).
5. Cost budget exhausted.
6. Safety violation detected.
7. User interrupts.

## Repeat detection

When the model proposes the *same* tool call (tool name + normalized args) for the N-th time within a window, the harness injects a targeted nudge into the next turn: *"You have attempted this exact call N times. Choose a different approach or escalate to the user."* Default `N=3`, window=last 10 steps.

Implemented as a Bloom-filter-backed counter keyed on `hash(tool_name + normalized_args)`.

## Observation reduction

Raw tool outputs can dwarf context. The loop never feeds back a raw observation of more than `max_obs_tokens` (default 2,000). Reductions, in order of preference:

1. If the tool is paginated (Grep head_limit, Read offset+limit), instruct the model to iterate — the "first page" is usually enough.
2. Summarize via a small, cached summarizer model.
3. Offload the full content to a file under `.orion/artifacts/<id>`, return a reference handle; the model can Read the file when it needs specifics.

## Prompt assembly and caching

The loop builds the model input as:

```
[ cached prefix: system + tool schemas + workspace summary ]
[ cached mid:    plan file + pinned memory + todo list     ]
[ dynamic:       recent N turns + current tool result      ]
```

Cache breakpoints are placed so the top two blocks usually hit. On a typical 40-step session, this reduces cost by 50–80% vs rebuilding the prompt each turn.

## Failure modes the loop explicitly handles

- **Infinite tool-retry** → repeat detection.
- **Context explosion** → compaction trigger + observation reduction.
- **Runaway spend** → hard cost cap.
- **Silent drift** → after every N steps, the loop re-injects the plan summary + current todo item; combats context rot.
- **Tool failure cascades** → tool errors are *data*, not exceptions; the model sees the error and can re-plan.

## Metrics

Emitted per step:
- `step_count`
- `tokens_in`, `tokens_out`, `tokens_cached`
- `cost_usd_step`, `cost_usd_cumulative`
- `tool_call_count`, per-tool latency
- `hook_fire_count`, `hook_block_count`
- `compaction_fired` (bool)
- `safety_flag` (bool)

All go through [block 09 — observability](09-observability.md).

## Why this matters

The loop is where most "agent weirdness" originates — infinite loops, drift, explosion, bizarre retries. Making the loop *boring* (small, explicit, heavily instrumented) is the precondition for every other block to do its job.
