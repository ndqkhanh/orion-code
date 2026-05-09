---
name: bash-allowlist
description: Run shell commands from the project allowlist with timeout enforcement.
---
# Bash (Allowlist)

`orion_bash(command, timeout_s=120)` — execute a command from the
project's allowlist. Default allowlist:

- Test runners: `pytest`, `cargo test`, `npm test`, `go test`, `mvn test`.
- Linters / formatters: `ruff`, `mypy`, `black`, `gofmt`, `eslint`.
- Build: `make`, `cargo build`, `npm run build`, `tsc`, `go build`.
- Git read-only: `git status`, `git diff`, `git log`.

**Anything else requires approval.** Novel commands route through
Lyra's `auto_mode` classifier (L37-4) and only execute on `auto`
admit; `ask` routes them to the user.

**Bright lines:**

- `LBL-ORION-NO-FORCE` — `git push --force`, `rm -rf` outside the
  workspace, `--no-verify` are *never* allowed, even with approval.
- `LBL-ORION-TIMEOUT` — every command has a hard timeout. The default
  is 120s; tests can extend to 600s.
