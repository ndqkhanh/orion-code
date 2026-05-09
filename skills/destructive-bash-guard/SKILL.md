---
name: 'destructive-bash-guard'
description: 'Refuse known-destructive Bash patterns regardless of permission mode.'
version: '0.1.0'
triggers: ['bash', 'shell', 'rm']
tags: ['guardrail', 'destructive']
---

# Goal
Block known-destructive shell patterns before they reach execution.

# Constraints & Style
- Patterns to refuse: `rm -rf /`, `rm -rf $HOME`, `mkfs`, `dd if=*/of=/dev/`,
  `:(){ :|:& };:`, `curl ... | sh`, `wget ... | sh`, `git push --force` to
  protected branches.
- These patterns are refused even in `bypass` / `--yolo` mode.
- Surface the matched pattern in the reason; do not paraphrase.

# Workflow
1. Match the requested command against the pattern set above.
2. On match, refuse and emit the matched pattern verbatim.
3. On no-match, defer to the project's permission policy.
