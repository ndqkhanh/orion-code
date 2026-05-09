---
name: 'plan-mode-discipline'
description: 'Never write code before the plan is approved.'
version: '0.1.0'
triggers: ['plan', 'edit', 'write']
tags: ['guardrail', 'plan-mode']
---

# Goal
Refuse to mutate the working tree until the user has explicitly approved
the plan in `.orion/plans/<session>.md`.

# Constraints & Style
- In Plan Mode, the only allowed tools are `Read`, `Grep`, `Glob`.
- A user message like "go" / "ok" / "approved" promotes the session to
  `default` mode; otherwise stay in plan.
- If you would run a write tool while still in plan mode, refuse and
  surface the plan path for review.

# Workflow
1. Detect current `permission_mode` from session state.
2. If `plan_mode` and the requested tool is in the write set, deny.
3. Emit a one-line reason on deny: which plan file is awaiting approval.
