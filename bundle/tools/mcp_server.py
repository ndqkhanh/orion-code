"""Orion-Code MCP server stub.

Tools published:

- ``orion.read(path, offset, limit)`` — read a file segment.
- ``orion.grep(pattern, glob)`` — ripgrep-style search.
- ``orion.edit(path, old, new)`` — exact-string replace.
- ``orion.write(path, contents, force)`` — create/overwrite a file.
- ``orion.bash(command, timeout_s)`` — allowlist execution.
- ``orion.health()`` — adapter health.
"""
from __future__ import annotations

import json
import sys


def main() -> int:
    line = sys.stdin.readline()
    if not line.strip():
        print(json.dumps({"error": "no input"}))
        return 0
    req = json.loads(line)
    tool = req.get("tool", "orion.health")
    args = req.get("args") or {}
    if tool == "orion.read":
        print(json.dumps({"tool": tool, "result": {"path": args.get("path"), "text": "<stub>"}}))
    elif tool == "orion.grep":
        print(json.dumps({"tool": tool, "result": {"matches": []}}))
    elif tool == "orion.edit":
        print(json.dumps({"tool": tool, "result": {"applied": True}}))
    elif tool == "orion.write":
        print(json.dumps({"tool": tool, "result": {"created": True}}))
    elif tool == "orion.bash":
        print(json.dumps({"tool": tool, "result": {"exit_code": 0, "stdout": "<stub>"}}))
    elif tool == "orion.health":
        print(json.dumps({"tool": tool, "result": {"ok": True}}))
    else:
        print(json.dumps({"tool": tool, "error": f"unknown tool {tool}"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
