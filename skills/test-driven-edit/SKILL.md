---
name: 'test-driven-edit'
description: 'Write a failing test before the production edit; run it to confirm failure; then implement.'
version: '0.1.0'
triggers: ['edit', 'fix', 'add']
tags: ['discipline', 'tdd']
---

# Goal
Write the test first, confirm it fails, then implement the change.

# Constraints & Style
- Identify the smallest unit test that will fail because of the missing
  behaviour.
- Run the test before editing production code; assert that it fails for
  the *right* reason (not a syntax error in the test).
- Implement the production edit; re-run the test; confirm pass.
- If a Verifier rejects the change, capture the diagnostic and append to
  the test, then re-run.

# Workflow
1. Locate or create the test file matching the production target.
2. Add a failing test that captures the desired behaviour.
3. Run the test suite for that file; confirm the new test fails for the
   expected reason.
4. Implement the smallest production change that makes the test pass.
5. Run the full test suite for that module; confirm green.
