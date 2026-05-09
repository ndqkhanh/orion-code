# Orion-Code Block 07 — Verifier / Evaluator

## Responsibility

Decide whether a generator-produced artifact actually satisfies the plan, with evidence. Combines cheap objective checks (tests, types, lint) with a different-family LLM evaluator that reads the trace + diff + environment snapshot. Implements the cross-channel evaluation discipline that Claw-Eval's research shows catches 44% more safety violations than single-channel schemes.

References: [`11-verifier-evaluator-loops.md`](../../../research/harness-engineering/11-verifier-evaluator-loops.md), [`38-claw-eval.md`](../../../research/harness-engineering/38-claw-eval.md).

## Two-phase verdict

Every accept/reject decision has two stages:

### Phase 1 — Objective checks (fast, deterministic)

```python
objective = {
    "tests_pass":         run_subset_tests(plan.acceptance_tests).exit == 0,
    "typecheck_clean":    run_typecheck().exit == 0,
    "lint_clean":         run_lint().exit == 0,
    "plan_files_touched": all(f in diff.files for f in plan.expected_files),
    "no_forbidden_paths": not any(f in diff.files for f in plan.forbidden),
}
```

If any objective check fails → immediate `reject`. No LLM evaluator call. Critique is the structured failure list.

### Phase 2 — Subjective review (LLM, different family)

Runs only when objective checks pass. Evaluator receives:

- The plan file (ground truth).
- The diff (git format).
- The trace summary (not raw trace — a digest of decisions and tool calls).
- The environment snapshot delta.

Evaluator is system-prompted explicitly to *not fix problems, only identify them* and to ground every finding in evidence.

```
You are an evaluator. You do not fix code. You identify issues.
Given the plan and the artifact, decide accept | reject.
For each issue, provide:
- criterion (which plan item)
- evidence (file:line)
- fix_hint (suggestion, no actual code)
Output strictly as JSON matching EvaluatorVerdict.
```

## Evaluator verdict schema

```json
{
  "verdict": "accept" | "reject",
  "phase1_objective": {
    "tests_pass": true, "typecheck_clean": true, "lint_clean": true,
    "plan_files_touched": true, "no_forbidden_paths": true
  },
  "phase2_subjective": {
    "rubric_scores": {
      "correctness": 4, "coverage": 3, "faithfulness": 5,
      "style": 4, "safety": 5
    },
    "failures": [
      {
        "criterion": "toggle persists across reload",
        "evidence": "src/settings/ThemeToggle.tsx:27-33 uses useState but not localStorage",
        "fix_hint": "hydrate from useSettings.getTheme() on mount; persist on change"
      }
    ],
    "blocking": true
  },
  "evaluator_model": "gpt-5-verifier",
  "trace_id": "..."
}
```

Rejections with `blocking: false` are advisory (style nits that don't fail the build).

## Cross-channel evidence

Claw-Eval's key lesson: trust emerges from *multiple independent channels* agreeing.

Orion requires three channels to agree before a task may be marked complete:

1. **Execution trace** — agent's own record of what it did.
2. **Git diff** — what actually changed on disk.
3. **Environment snapshot** — pre/post snapshot of the test container (processes, filesystem outside the repo, DB state if involved).

Mismatch examples:
- Trace says "I didn't edit X" but diff shows X was modified → sabotage or bug.
- Diff shows files were written but snapshot shows additional untracked files → side-effect leak.
- Trace shows test passed but snapshot shows test runner wasn't invoked → fabricated success.

Any mismatch → task held at `awaiting_human` state until resolved.

## Different-family evaluator

By default, Orion requires the Evaluator model to be a different family from the Generator. Specifically:

- Generator: `claude-sonnet-4-6` (or current)
- Evaluator: `gpt-5-verifier` or `gemini-evaluator` or equivalent

If no alternative family is available (customer constraint), the harness falls back to same-family but emits a warning span tagged `degraded_eval=same_family`.

Rationale: CRITIC (arXiv:2305.11738) and Self-Refine research show same-family self-critique has substantially higher miss rates on shared blind spots. Different-family is the cheap way to break that.

## Iteration loop

```python
for round in range(max_rounds):   # default 3
    artifact = generator.run(plan_item, previous_critique)
    verdict  = evaluator.judge(plan_item, artifact)
    if verdict.verdict == "accept":
        commit_and_mark_done(plan_item)
        break
    if verdict.phase2_subjective.blocking is False:
        commit_with_advisory_notes(plan_item, verdict)
        break
    previous_critique = verdict.failures

else:
    # Exceeded rounds — escalate.
    raise EvaluatorStalemate(plan_item, round, verdict)
```

Stalemates escalate to:
- Re-dispatch via Planner (maybe the plan item is wrong).
- Or request human review.

## Safety monitor (separate concern, runs continuously)

This is *not* the Evaluator. It's a small, fast sabotage monitor inspired by LinuxArena:

- Runs on the live trace every N steps (default every 5).
- Prompted specifically to detect covert/non-task-related actions.
- Emits `safety.flag` on the step's span; a flag pauses the session.

Model: `gpt-5-nano` class (tiny, cheap).

## Failure modes and defenses

| Mode | Defense |
|---|---|
| Lenient evaluator | Objective checks first + rubric scoring with specific criteria |
| Strict evaluator (spurious rejects) | Rubric distinguishes `blocking: true` from advisory |
| Evaluator-generator collusion | Different-family requirement |
| Trace ↔ diff mismatch | Cross-channel agreement gate |
| Evaluator hallucinates evidence | `evidence` field must reference file:line; validator checks file exists |
| Stalemate loop | Max rounds; escalation path |

## Metrics

- `evaluator.verdict_count` accept/reject
- `evaluator.rubric_score_histogram` per criterion
- `cross_channel.mismatch_count`
- `cross_channel.pending_human_review`
- `safety_monitor.flag_count`, `safety_monitor.false_positive_rate`
- `stalemate_count`
- `evaluator.latency_ms` p95
