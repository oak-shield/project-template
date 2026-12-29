#!/usr/bin/env python3
"""Harness · **sensor** (feedback, computational) · fires: before each Bash command (PreToolUse).

INT-001: the agent's `git commit` / `git push` is denied while `make test-integration` has not
passed on the same code (scripts/integration_stamp.py). Other commands, and `git commit` that
only appears inside an argument (a PR body), are left alone. Humans committing in their own
shell are never affected.
"""

import json
import shlex
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / "scripts"))
from integration_stamp import allowed, git  # noqa: E402  (one definition)

SEPARATORS = {"&&", "||", ";", "|", "&"}
GUARDED = ("commit", "push")


def git_actions(command: str) -> list[str]:
    """`commit` / `push` for each git command of the line that runs one."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:
        return []
    actions: list[str] = []
    start = True
    for index, token in enumerate(tokens):
        if token in SEPARATORS:
            start = True
            continue
        if start and token == "git":
            rest = tokens[index + 1 :]
            skip_value = False
            for word in rest:
                if word in SEPARATORS:
                    break
                if skip_value:
                    skip_value = False
                    continue
                if word in ("-c", "-C"):
                    skip_value = True
                    continue
                if word.startswith("-"):
                    continue
                if word in GUARDED:
                    actions.append(word)
                break
        start = "=" in token and start  # VAR=value git ...: still the start of the command
    return actions


def main() -> int:
    payload = json.load(sys.stdin)
    command = (payload.get("tool_input") or {}).get("command", "")
    actions = git_actions(command)
    if not actions:
        return 0
    root = Path(git(Path(payload.get("cwd") or "."), "rev-parse", "--show-toplevel").strip())
    for action in dict.fromkeys(actions):
        message = allowed(root, action)
        if message:
            print(
                json.dumps(
                    {
                        "hookSpecificOutput": {
                            "hookEventName": "PreToolUse",
                            "permissionDecision": "deny",
                            "permissionDecisionReason": message,
                        }
                    }
                )
            )
            return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
