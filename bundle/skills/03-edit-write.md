---
name: edit-write
description: Surgical edit + new-file write primitives.
---
# Edit & Write

- `orion_edit(path, old, new)` — exact-string replace. Fails if
  `old` is not unique (callers add context to disambiguate). Always
  preserves indentation.
- `orion_write(path, contents)` — overwrite or create. Refuses to
  write to a file that already exists unless `force=true` (forces
  the caller to read-then-overwrite explicitly).

**Bright lines:**

- `LBL-ORION-EDIT-UNIQUE` — `old` must be unique in the file.
- `LBL-ORION-WRITE-EXISTS` — overwriting an existing file requires
  explicit force flag.
