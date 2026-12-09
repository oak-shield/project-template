#!/usr/bin/env python3
"""Harness · **sensor** (feedback, computational) · fires: after each Edit/Write (PostToolUse).

Auto-fix and format the edited Python file with ruff.

Whatever ruff cannot fix is sent back to Claude (exit code 2 + stderr) right away.
"""

import json
import subprocess
import sys
from pathlib import Path


def main() -> int:
    payload = json.load(sys.stdin)
    file_path = (payload.get("tool_input") or {}).get("file_path", "")
    if not file_path.endswith(".py") or not Path(file_path).exists():
        return 0

    project = Path(payload.get("cwd") or ".")
    run = lambda *args: subprocess.run(  # noqa: E731
        ["uv", "run", "--quiet", "ruff", *args, file_path],
        cwd=project,
        capture_output=True,
        text=True,
    )
    run("check", "--fix", "--quiet")
    run("format", "--quiet")
    remaining = run("check", "--output-format", "concise")
    if remaining.returncode == 0:
        return 0

    print(
        f"ruff found problems it could not auto-fix in {file_path}:\n"
        f"{remaining.stdout.strip()}\n"
        "Fix them now (see https://docs.astral.sh/ruff/rules/ for each code).",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
