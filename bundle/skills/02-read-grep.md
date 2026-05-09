---
name: read-grep
description: Workspace navigation — read files, grep for symbols / patterns.
---
# Read & Grep

Two complementary primitives:

- `orion_read(path, offset=0, limit=2000)` — read a file (or a
  segment). Always reads at least 200 lines for context.
- `orion_grep(pattern, glob='**/*', cwd=None)` — search code with
  ripgrep-style semantics. Returns matches with `path:line:text`.

**Read first.** Never edit a file you haven't read at least once in
the current session.

**Grep before edit.** When renaming, find every reference first:
`orion_grep('\\boldName\\b')`.
