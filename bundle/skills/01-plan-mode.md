---
name: plan-mode
description: Read-only design phase before any mutation.
---
# Plan Mode

Enter plan mode for any non-trivial task. In plan mode you can read
files, grep, run read-only commands, and study the codebase — you
*cannot* mutate anything.

**Output of plan mode:** a structured plan:

```yaml
plan:
  goal: <one-line restatement>
  files_changed:
    - path/to/file.py    # what changes here
    - path/to/test.py    # new tests
  tests_run:
    - tests/test_foo.py
  risks:
    - <risk> -> <mitigation>
  reversibility: <how to revert>
```

Plan mode exits when the user `/approve`s. Then you switch to
implement mode.
