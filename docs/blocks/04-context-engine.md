# Orion-Code Block 04 — Context Engine

## Responsibility

Assemble the prompt each turn; decide what to compact, offload, or drop; keep attention anchored on the current plan item; maintain session memory across compactions. The Context Engine is where the Four Pillars ([44](../../../research/harness-engineering/44-four-pillars-harness-engineering.md)) become code.

Reference techniques: [`08-context-compaction.md`](../../../research/harness-engineering/08-context-compaction.md), [`09-memory-files.md`](../../../research/harness-engineering/09-memory-files.md), [`46-components-of-coding-agent.md`](../../../research/harness-engineering/46-components-of-coding-agent.md).

## The five-layer context pipeline

Each turn, the Context Engine produces the prompt by concatenating:

```
[L1] Cached system prefix
     - base system prompt
     - tool schemas (stable subset per permission mode)
     - workspace summary (live repo context, refreshed on file-set change)

[L2] Cached mid
     - plan file (pinned)
     - memory index (MEMORY.md, always)
     - selectively expanded memory bodies (hot topics)
     - current todo list (pinned)

[L3] Compacted history
     - structured summary of turns older than recent N
     - retained verbatim: decisions, files touched, failed approaches, open questions

[L4] Recent raw turns
     - last N full turns (default N=5) to preserve formatting inertia

[L5] This turn
     - new user message (if any)
     - previous step's tool result
```

Prompt-cache breakpoints: after L1 (very stable), after L2 (moderately stable). Anthropic/OpenAI caching then charges ~10% of normal cost on L1+L2 on cache hit.

## Workspace summary (L1)

Generated once per session, refreshed when the file set changes materially:

```
REPO
  root: /path
  languages: TypeScript, Python
  tests: pytest, jest
  build: make, vite
  key files: README.md, CLAUDE.md, package.json, requirements.txt
  ignored: (gitignore + .orion-ignore)

GIT
  branch: feature/dark-mode
  upstream: origin/feature/dark-mode
  clean: true

CONVENTIONS (from CLAUDE.md, condensed)
  - PEP8 + type hints
  - 2-space indent in TS; 4-space in Python
  - Tests colocated with source
```

Refresh triggers: new files matching a tracked extension, branch change, pull of upstream, explicit user reset.

## Tiered memory (L2)

- **Index** (`.orion/memory/MEMORY.md`) — always loaded. One line per memory file. Capped at 200 lines.
- **Bodies** — loaded on demand, when a turn's content matches a memory's `description` frontmatter.
- **Pinned memories** — specific files the user has marked as always-load (e.g., "Our DB choice is Postgres"). Never compacted.

Matching is currently embedding-based (cheap local embedder, top-K by cosine similarity); a simple keyword match is used as fallback.

## Compaction (L3)

Triggered when transcript tokens > 75% of the window or when a single observation lands that alone exceeds 15% of the window.

Compaction is **structured**, not free-form:

```markdown
## Compacted history up to step 27

**Goal.** Add dark-mode toggle to /settings.

**Decisions.**
- Using CSS vars, not Tailwind dark: (discussed step 4 with user).
- Store in localStorage key `ui.theme`.

**Files touched.**
- src/settings/ThemeToggle.tsx (new)
- src/lib/theme.ts:1-42 (added store)
- src/components/Header.tsx:18-24 (consumed store)

**Findings.**
- `useSettings` hook exists at src/hooks/useSettings.ts:11, already persisted to localStorage — reused.
- Storybook theme decorator update pending.

**Open questions.**
- Default to system preference? (asked user step 20; awaiting)

**Failed approaches.**
- Tried Tailwind `dark:` first, abandoned: non-Tailwind components exist.
```

Preservation rules:
- Plan file is never compacted (it's in L2).
- Last N raw turns are never compacted (they're in L4).
- Decisions and failed approaches must survive every compaction cycle.

Compaction uses a summarizer model (same family as Generator, smaller variant), with a fixed prompt and temperature 0.

## Offload to files (ambient compaction)

When a tool returns a large result that might be needed later:

1. Write full content to `.orion/artifacts/<hash>.<ext>`.
2. Feed the model back only a summary + the path and content-hash.
3. The model can `Read` the file later if specifics matter.

This is *ambient* compaction — individual observations never bloat the transcript in the first place.

## Observation reduction

Called by [block 01 — agent loop](01-agent-loop.md) after every tool execution:

1. **Tool-paginated outputs** (Grep `head_limit`, Read `offset`) are left paginated; the model iterates.
2. **Large file reads** (>2k tokens): return first 2k + summary of the rest; model can request more.
3. **Test output:** preserve failing lines verbatim, summarize passing.
4. **Stack traces:** preserve the top N frames and the error line; drop the rest.
5. **Non-text (JSON, CSV):** parse lightly, return schema + first K rows; offload full to artifact.

## Anti-drift: plan-item re-injection

Every `re_anchor_every` steps (default 8), the Context Engine re-injects a terse reminder right after L2:

```
--- CURRENT FOCUS ---
Plan item: "Wire ThemeToggle into Header"
File list: src/settings/ThemeToggle.tsx, src/components/Header.tsx
Progress: Toggle created; Header integration next.
```

This directly targets HORIZON's "plan-divergence" and "context-forget" failure classes.

## Failure modes and mitigations

| Mode | Mitigation |
|---|---|
| Compaction drops a needed decision | Structured template mandates decisions section; tested via regression suite |
| Prompt cache miss explosion | Stable prefix discipline; cache breakpoints enforced by prompt builder |
| Memory bloat over weeks | Memory index capped; periodic consolidation with user review |
| Offloaded artifacts untracked | Artifact manifest with TTL; cleanup job |
| Workspace summary stale | Auto-refresh on file-set change + user force refresh |

## Observability

- `context.tokens_by_layer` (L1…L5) histogram per turn
- `context.cache_hit_rate`
- `compaction.fired_count`, `compaction.compression_ratio`
- `artifact.offload_count`, `artifact.reread_count`
- `plan_item_reanchor_count`
