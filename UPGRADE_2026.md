# Orion-Code — May-2026 Upgrade Stub

> Companion to [`../CROSS_PROJECT_UPGRADE_PLAN_2026.md`](../CROSS_PROJECT_UPGRADE_PLAN_2026.md)
> and [`../lyra/LYRA_V3_11_SOTA_2026_PLAN.md`](../lyra/LYRA_V3_11_SOTA_2026_PLAN.md). Per the
> cross-project matrix, Orion-Code is **W2** — bundle the coding agent
> so any developer can `lyra bundle install ./orion-code/bundle/` and
> get Orion-Code's planning + sandbox + verifier capabilities under
> Lyra's Argus cascade.

## Headline gap (vs 2026 SOTA)

- **No `bundle/`** — coding-agent skills (read/write/grep/edit/bash +
  plan-mode gate) are not packaged as a Software 3.0 source artefact
  ([`docs/239`](../../docs/239-software-3-0-paradigm.md)).
- **No cross-harness export** — same skills not yet available to
  Cursor / Codex / Claude Code users via `lyra bundle export --target X`.
- **No Agent Teams role** — Orion-Code does not yet declare itself as a
  Lyra Agent Teams ([`docs/250`](../../docs/250-anthropic-agent-teams.md))
  teammate kind (e.g., `orion-coder` for refactor / review work).

## Smallest upgrade

```text
orion-code/bundle/
├── bundle.yaml                # SourceBundle manifest
├── persona.md                 # "you are an autonomous coding agent..."
├── skills/
│   ├── 01-plan-mode.md
│   ├── 02-read-grep.md
│   ├── 03-edit-write.md
│   ├── 04-bash-allowlist.md
│   └── 05-verifier-gate.md
├── tools/
│   └── mcp_server.py          # exposes Read/Grep/Edit/Write/Bash via MCP
├── memory/
│   └── seed.md                # default coding conventions
├── evals/
│   ├── golden.jsonl           # 20+ smoke evals (parse-fix-test loop)
│   └── rubric.md
└── verifier/
    └── checker.py             # delegates to project's pytest
```

After landing, the existing Orion-Code MVP keeps running unchanged at
port 8001; the new bundle is *parallel infrastructure* that lets
Orion-Code be installed *into other harnesses*.

## Lyra Agent Teams role declaration

Add `bundle/skills/00-team-role.md` declaring:

```yaml
---
name: orion-coder
description: a coding teammate — owns parse / fix / test / commit
team_kind: spoke
default_model: smart
---
```

This makes Orion-Code spawnable as a teammate from Lyra's
`LeadSession.spawn(TeammateSpec(name="coder", subagent="orion-coder"))`.

## Test plan

- 6+ tests covering bundle validation, skill registration via Argus,
  MCP server tool surface, and a smoke-eval pass rate ≥0.95 for the
  20-trace golden set.

## Sequencing

W2 in the cross-project plan — depends on Lyra v3.11 L311-4 / L311-5
landing first.

## Related Lyra phases

- L311-4 SourceBundle — defines the bundle contract this directory
  implements.
- L311-5 AgentInstaller — installs this bundle into a Lyra runtime.
- L311-9 Cross-harness export — emits the Cursor / Claude Code / Codex
  views.
- L38-1 Argus cascade — routes coding queries to this bundle's skills.
