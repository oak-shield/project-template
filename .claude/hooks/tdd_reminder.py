#!/usr/bin/env python3
"""Harness · **guide** (feedforward, computational) · fires: before each Edit/Write (PreToolUse).

TDD reminder, never blocking. Before Claude edits src/, it adds a nudge to its context when:
- no test has changed yet: start from a failing test;
- inside-out: a lower layer of the same module (infra < application < presentation) changed
  without a test of its own: test and finish that layer first.
Silent when `.claude/hooks/.no_behaviour_change` declares a pure refactor.
The checks themselves run at the end of the turn: scripts/revert_check.py (TDD-001..003).
"""

import json
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / "scripts"))
from revert_check import LAYERS, PERSISTENCE, src_layer, test_layer  # noqa: E402  (one definition)

MARKER = ".claude/hooks/.no_behaviour_change"
NO_TEST = (
    "TDD reminder: you are editing src/ but no test has changed yet. If this changes "
    "behaviour, write the test first and see it fail for the right reason (skill `tdd`); "
    "the revert check will verify it at the end of the turn. Pure refactor? Write the "
    f"reason to {MARKER}."
)
INSIDE_OUT = (
    "TDD reminder (inside-out): {lower} changed but none of its own tests did. Finish the "
    "lower layer first: its test, red, then green (skill `tdd`). TDD-003 checks each layer."
)


def changed_paths(project: Path) -> list[str]:
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all", "--", "src/", "tests/"],
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
    )
    if status.returncode != 0:
        return []
    return [line[3:].split(" -> ")[-1].strip('"') for line in status.stdout.splitlines()]


def reminders(edited: str, changed: list[str]) -> list[str]:
    tests = [p for p in changed if p.startswith("tests/")]
    if not tests:
        return [NO_TEST]
    layer = src_layer(edited)
    if layer is None:
        return []
    module, name = layer.split("/", 1)
    proven = {test_layer(t) for t in tests}
    position = LAYERS.index(name.split("/")[0])
    lower = [f"{module}/{n}" for n in LAYERS[:position]]
    if position > 0:
        lower.append(f"{module}/{PERSISTENCE}")
    return [
        INSIDE_OUT.format(lower=lay)
        for lay in lower
        if lay not in proven and any(src_layer(p) == lay for p in changed)
    ]


def main() -> int:
    payload = json.load(sys.stdin)
    project = Path(payload.get("cwd") or ".").resolve()
    file_path = (payload.get("tool_input") or {}).get("file_path", "")
    try:
        relative = Path(file_path).resolve().relative_to(project)
    except ValueError:
        return 0
    if relative.parts[:1] != ("src",) or (project / MARKER).is_file():
        return 0

    messages = reminders(relative.as_posix(), changed_paths(project))
    if messages:
        context = "\n".join(messages)
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "additionalContext": context,
                    }
                }
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
