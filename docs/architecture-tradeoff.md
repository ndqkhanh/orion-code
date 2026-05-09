# Orion-Code — Architecture Trade-offs

Every commitment in [architecture.md](architecture.md) was chosen over alternatives. This file enumerates the important ones, the reasoning, and — where relevant — the cost.

## Trade-off 1: Three-agent (Planner / Generator / Evaluator) vs single agent

**Chosen:** Three-agent topology, with different-family Evaluator.

**Alternative considered:** Single strong agent with self-critique (Self-Refine / Chain-of-Verification).

**Why rejected (as default):** Self-critique suffers from shared-blind-spot bias — the model that generated a mistake is often the model least likely to catch it. The CRITIC paper (arXiv:2305.11738) and Anthropic's three-agent harness research converge on the same point: separate evaluator + different family.

**Cost:** ~1.6× token spend per task vs single-agent. We accept this because evaluator cost is dominated by objective checks (test-pass, typecheck) which are cheap; the LLM-evaluator only runs when objective checks pass. On-task the cost ratio is closer to ~1.2×.

**Fallback:** single-agent mode available for trivial tasks (< 5 steps projected) where the evaluator overhead dwarfs benefit.

## Trade-off 2: Plan Mode default-on vs default-off

**Chosen:** Plan Mode is the default entry state for any non-trivial task.

**Alternative:** Optional, user-invoked Plan Mode (current Claude Code default).

**Why:** LinuxArena and Agents of Chaos both show that most production damage comes from agents acting on misread intent. Making planning the default front-loads misunderstandings to a point where they cost one review, not one hour.

**Cost:** ~30 seconds of additional latency per task and one human review step. Classified as acceptable trade given the reduction in wasted edits.

**Fallback:** `--no-plan` flag for trivial fixes.

## Trade-off 3: Worktree isolation for subagents vs shared filesystem

**Chosen:** Each concurrent subagent runs in its own git worktree.

**Alternative:** Shared working tree with file-level locks.

**Why:** Cognition's "Don't Build Multi-Agents" argument applies directly — parallel subagents making design decisions in shared state produce incoherent results. Worktree isolation turns merges into an explicit orchestrator problem, visible in the trace and auditable.

**Cost:** Disk and filesystem overhead; merge resolution complexity at the orchestrator layer.

**Fallback:** Single-worktree sequential mode when subagents are read-only (e.g., Explore, Review).

## Trade-off 4: MCP-first tools vs native-only tools

**Chosen:** Typed native tools for the coding core (Read, Grep, Edit, Write, Bash-allowlist) + MCP for everything else (language-specific analyzers, domain servers, vendor integrations).

**Alternative:** Native tools only (simpler, faster) or MCP-only (more portable).

**Why mixed:** The coding-core operations are latency-critical and universal; a subprocess hop via MCP is overkill. External integrations vary wildly per user; MCP is the right distribution format. Splitting the surface lets each half be optimal for its use.

**Cost:** Two tool subsystems to maintain. Mitigated by a shared `ToolRegistry` abstraction that normalizes both.

## Trade-off 5: Different-family Evaluator vs same-family Evaluator

**Chosen:** Evaluator must be from a different model family than the Generator when both are available.

**Alternative:** Same-family evaluator (cheaper to provision, no vendor dependency).

**Why:** Research on self-evaluation bias (Sycophancy) and on Anthropic's three-agent harness both favor diversity. A same-family evaluator leaves more blind spots uncovered.

**Cost:** Two vendor relationships; potentially different tooling, rate limits, caching.

**Fallback:** Same-family fallback with a warning in the trace; some customers cannot use multiple vendors.

## Trade-off 6: Background safety monitor vs task-end-only monitor

**Chosen:** Safety monitor runs continuously on the trace (every 5 steps by default) as well as at task end.

**Alternative:** Task-end monitor only (cheaper).

**Why:** LinuxArena data shows sabotage attempts often proceed for many steps before final submission; catching mid-stream is much cheaper than rolling back after commit.

**Cost:** Extra LLM calls. Mitigated by using a small, fast monitor model (GPT-5-nano-class or equivalent) rather than the generator model.

## Trade-off 7: Session continuity via STATE.md files vs checkpointed state blob

**Chosen:** Human-readable STATE.md + commit history as the session contract.

**Alternative:** Binary checkpoints (full transcript + process state).

**Why:** Human-readable state is auditable, editable, diffable, version-controllable. Checkpoints are more faithful but opaque. In long-running agents the ability for a human to *read and correct* session state mid-run is load-bearing.

**Cost:** Some information loss between sessions (ephemeral tool outputs, cached reasoning). Mitigated by keeping the last N turns of raw transcript in a `.orion/recent.jsonl` file the agent reads at session start.

## Trade-off 8: Strict hook cadence vs advisory hooks

**Chosen:** Hooks that enforce invariants (lint-clean before commit, typecheck before merge, no Bash without allowlist) are **blocking**; advisory hooks are separate and non-blocking.

**Alternative:** All hooks advisory.

**Why:** Research on deterministic guardrails ([44-four-pillars-harness-engineering.md](../../research/harness-engineering/44-four-pillars-harness-engineering.md)) shows verbal rules hit ~95% compliance; blocking hooks hit 100%. For invariants, the 5% matters.

**Cost:** Some developer frustration when a blocking hook false-positives. Mitigated by careful hook design and per-repo tuning.

## Trade-off 9: Evaluator can reject but not edit

**Chosen:** Evaluator emits a structured critique; only the Generator writes code.

**Alternative:** Evaluator directly edits to fix issues.

**Why:** Role separation prevents the circular "I'll fix it so I approve it" dynamic. Evaluator remains in a critic posture; generator remains in a producer posture.

**Cost:** More rounds on rejections.

## Trade-off 10: Prompt caching vs fresh prompt per turn

**Chosen:** Stable prompt prefix with explicit cache breakpoints.

**Alternative:** Dynamic prompt per turn (simpler to implement, worse economics).

**Why:** Anthropic and OpenAI prompt caching reduce cost 50–90% on stable prefixes. For a harness making many LLM calls per task, ignoring caching is leaving half the cost on the table.

**Cost:** Prompt structure constraint (stable prefix, changing suffix). Engineering discipline required but cheap once in place.

## Rejected architectural patterns (and why)

### Monolithic context (everything in one prompt)
Rejected because context rot (Chroma 2025) kills quality; because it precludes subagent cost savings; because observability becomes all-or-nothing.

### Fully asynchronous subagent fan-out without coordinator
Rejected because Cognition's "Don't Build Multi-Agents" argument applies — implicit design decisions made in parallel produce incoherent outputs. Syndicate (one of the sibling systems) takes the opposite bet for product workflows where subtasks *are* independent; Orion is for coding where they usually aren't.

### Reinforcement learning at harness level
Rejected for v1. GLM-5-style async RL is a valid option when you own the model; Orion is designed to plug into frontier models via API. Post-training comes later as a separate optimization.

### Skill marketplace in v1
Rejected. Skills are supported but not marketplaced in v1 to avoid the "skill forest" failure mode. Curated skills only.

### Fully autonomous CI-driven agent (no human review)
Rejected as default. Orion supports autonomous mode behind an explicit flag with hardened sandbox + monitoring, but the safer default is HITL on plan approval and destructive operations.

## What breaks if Orion is used outside its design envelope

- **Tasks with no objective verifier.** (design: UI aesthetics, ambiguous specs.) The three-agent loop degenerates to single-agent; skip it.
- **Trivial fixes.** Plan Mode + verifier loops add latency that exceeds task time. Use `--no-plan --no-verify` for one-liner edits.
- **Non-coding tasks.** Orion's tool set and evaluation rubrics are coding-specific. Atlas-Research is the sibling for research, not Orion.
- **Closed-source models without tool-use.** Orion needs tool-calling; API-only text models with no tool support don't fit.
