---
name: verifier-gate
description: Verifier-gated commit — green-tests-or-revert.
---
# Verifier Gate

Every diff that claims "done" must pass the project's verifier.
Workflow:

1. Apply the diff.
2. Run the verifier (`pytest -x`, `cargo test`, etc.) under
   `orion_bash` with the project's configured budget.
3. If green: emit `verifier.pass` event and proceed to commit.
4. If red: emit `verifier.fail` event with stderr; revert the diff
   (or fix and retry within the iteration budget).

**Bright lines:**

- `LBL-ORION-NO-COMMIT-RED` — never commit a red diff; verifier
  failure forces revert or fix.
- `LBL-ORION-NO-SKIP` — verifier cannot be skipped via `--no-verify`,
  `pytest -k slow`, etc. Skipping = failing.
