# Orion-Code seed memory

## Default plan-mode prompt

```
Read the task. Read the relevant files. Read the failing test (if any).
Output a structured plan with: goal, files_changed, tests_run, risks,
reversibility. Do not mutate anything in this phase.
```

## Default verifier per language

| Language | Default verifier |
|---|---|
| Python | `pytest -x --tb=short` |
| Rust | `cargo test --no-fail-fast` |
| Go | `go test ./...` |
| TypeScript / JavaScript | `npm test` |
| Java | `mvn test -fae` |

## Default commit message style

Conventional Commits with the *why* in the subject:

- `feat: add CSV export to reports — analyst feedback re: scrolling pagination`
- `fix: skip empty rows in cart pricing — prevented ZeroDivisionError on /checkout`

The *what* lives in the diff; the subject explains motivation.
