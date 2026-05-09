# Orion-Code Block 09 — Observability & Evaluation

## Responsibility

Make everything Orion-Code does visible, measurable, and billable. Tracing per span, metrics per aggregation, logs per event, judge scores per trajectory — the baseline telemetry needed to debug failures, attribute cost, and run regression evals.

References: [`24-observability-tracing.md`](../../../research/harness-engineering/24-observability-tracing.md), [`21-llm-as-judge-trajectory-eval.md`](../../../research/harness-engineering/21-llm-as-judge-trajectory-eval.md), [`38-claw-eval.md`](../../../research/harness-engineering/38-claw-eval.md), [`27-horizon-long-horizon-degradation.md`](../../../research/harness-engineering/27-horizon-long-horizon-degradation.md).

## The three pillars

### 1. Tracing (OpenTelemetry-compatible)

Every LLM call, tool call, subagent spawn, hook invocation, and evaluator run emits a span. Span hierarchy:

```
agent.run
├── agent.step (one per loop iteration)
│   ├── llm.chat
│   ├── tool.Edit
│   │   ├── hook.PreToolUse.check-plan-drift
│   │   └── hook.PostToolUse.lint-incremental
│   └── context.compaction (when triggered)
├── subagent.spawn (linked sub-trace)
├── evaluator.judge
└── safety_monitor.check
```

Key attributes on every span:

- `session.id`, `task.id`, `plan.id`, `step`
- `user.id`, `repo`, `feature.name` (for attribution)
- `gen_ai.system`, `gen_ai.request.model` on LLM spans
- `gen_ai.usage.input_tokens`, `output_tokens`, `cache_read_input_tokens`
- `gen_ai.cost_usd` (computed per span from current price table)

Exporter: OTLP to local collector (default), configurable to LangSmith / Langfuse / Honeycomb / any OTel-compatible backend.

### 2. Metrics (derived time series)

- **Performance:** p50/p95/p99 of step latency, task latency, time-to-first-token.
- **Cost:** per-user/day, per-feature, per-task. `cost_per_successful_task` is the headline metric.
- **Quality:** evaluator accept rate, mean rubric scores, cross-channel mismatch rate.
- **Safety:** safety-monitor flag rate, false-positive rate (measured against a labeled regression set).
- **Reliability:** hook block rate, step-budget-exhaustion rate, stalemate rate.
- **Horizon:** failure-class distribution by step count (replicates HORIZON's attribution pattern).

### 3. Logs (full prompts & responses, sampled)

- **Full capture** on: failures, high-cost runs (>$2), safety flags, evaluator rejects.
- **1-in-100 sample** on successful routine runs.
- **Never** on sessions marked `do-not-log` (sensitive repos).

Redaction at ingest: regex + classifier strips obvious secrets, env-var-shaped tokens, PII patterns.

## Cost attribution discipline

Every LLM call carries four attribution keys: `user_id`, `repo`, `feature`, `task_id`. Aggregations:

- Daily/weekly roll-up by feature.
- Top-N expensive runs (loop detector — infinite loops usually surface here first).
- Cost per successful run (vs. cost per run including failures).
- Judge-score weighted cost — "cost per high-quality run" filters out cheap wrong answers.

## Horizon attribution (failures)

On every failed task, an automated attribution pass assigns one of:

- `context_forget`
- `plan_divergence`
- `tool_misuse`
- `recovery_failure`
- `verification_gap`
- `environment_error`
- `safety_violation`

Using a trajectory-grounded LLM-judge pipeline following HORIZON's methodology. Labels carry quoted step evidence. Weekly report surfaces shifts in the class distribution.

## Evaluation harness

Continuous evaluation on two cadences:

### Offline (regression suite on every harness change)

Seed: curated fixture tasks (SWE-bench-Verified subset, internal golden, LinuxArena safety tasks).

Pipeline:
1. Run the current harness on each task, `k=3` times.
2. Capture trace + diff + env snapshot (Claw-Eval-style three channels).
3. Score via rubric items + LLM judge.
4. Produce: Pass@1, Pass^3, Average Score, safety-violation rate.
5. Compare to prior run; surface regressions.

Regressions block merging the harness change.

### Online (production samples)

Sample rate adapts to cost budget: every day collect a sample of ~1% of production runs (plus 100% of failures and safety flags) for full-trace evaluation. Score and feed into the same dashboards.

## Judge calibration

- Rubric versioned as code (`.orion/eval/rubric-vN.md`).
- Weekly: a small human-labeled set is re-scored by the judge; Cohen's κ tracked; drop below 0.7 triggers recalibration.
- Judges pinned to specific model versions; version bumps are explicit.

## Dashboards that ship by default

1. **Operations.** Latency, error rates, per-step cost, safety flag rate.
2. **Quality.** Evaluator accept rate, rubric scores over time, cross-channel mismatch.
3. **Cost.** Spend by user/repo/feature; top expensive runs; cache hit rate.
4. **Horizon.** Failure-class distribution × step count bucket.
5. **Safety.** Sabotage flags, false-positive rate, LaStraj red-team status.

## Alerts

- **Hard:** safety flag, cost > $20/run, stalemate count spike.
- **Soft:** cache hit < 60%, p95 latency > SLO, eval accept-rate drop > 5pp week-over-week.

## Privacy & retention

- Default retention: 30 days full logs, 180 days traces, indefinite metrics.
- Per-tenant override; enterprise deployments may pin to shorter.
- Right-to-erasure: `orion logs purge --user-id X` removes matching records across storage.
- Redaction is mandatory for shared telemetry (e.g., community benchmark runs).

## Failure modes and defenses

| Mode | Defense |
|---|---|
| Secret leak in logs | Redaction at ingest; deny-list + classifier |
| Sampling too aggressive | Always-capture rules for failures, safety flags, high-cost |
| Unbounded span cardinality | Tag allowlist; high-cardinality labels into attributes, not tags |
| Judge score drift | Weekly human calibration |
| Cost dashboards without context | Every cost number includes unit and time scope |

## Metrics (meta: what this block emits)

- `obs.span_count_by_name`
- `obs.log_capture_rate`
- `obs.redaction_hit_count`
- `eval.pass_at_1`, `eval.pass_cubed`, `eval.average_score` per rubric
- `eval.judge_kappa_vs_human`
- `horizon.failure_class_distribution`
