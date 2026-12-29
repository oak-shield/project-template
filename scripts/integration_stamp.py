#!/usr/bin/env python3
"""Harness · **sensor** (feedback, computational) · INT-001: no commit or push of code that the
integration and e2e tests never passed on.

`make test-integration` ends with `write`: it stamps the fingerprint of the content it tested.
The PreToolUse hook `.claude/hooks/integration_guard.py` calls `allowed()` before the agent's
`git commit` / `git push`, and denies them when the content differs from the stamp.

The fingerprint covers only what the tests run (RELEVANT): a commit of docs needs no new run.
It is taken from git's tree of that content, so the same files give the same fingerprint before
and after they are committed.

    scripts/integration_stamp.py write          # after a green make test-integration
    scripts/integration_stamp.py check commit   # exit 1 with [INT-001] when not allowed
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from harness.rules import Rule

STAMP = ".claude/hooks/.integration_green"
RELEVANT = ("alembic", "src", "tests", "pyproject.toml", "uv.lock")


def git(root: Path, *args: str, env: dict[str, str] | None = None) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, **(env or {})},
    ).stdout


def _fingerprint_of_tree(root: Path, tree: str) -> str:
    listing = git(root, "ls-tree", tree, "--", *RELEVANT)
    return hashlib.sha256(listing.encode()).hexdigest()


def working_fingerprint(root: Path) -> str:
    """The relevant content of the working tree, untracked files included (not ignored ones)."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        git(root, "add", "-A", env=env)
        tree = git(root, "write-tree", env=env).strip()
    return _fingerprint_of_tree(root, tree)


def commit_fingerprint(root: Path, ref: str) -> str | None:
    try:
        return _fingerprint_of_tree(root, f"{ref}^{{tree}}")
    except subprocess.CalledProcessError:
        return None  # no such ref (no upstream, empty repository)


def stamped(root: Path) -> str | None:
    stamp = root / STAMP
    return stamp.read_text().strip() if stamp.is_file() else None


def write(root: Path) -> None:
    stamp = root / STAMP
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.write_text(working_fingerprint(root) + "\n")


def allowed(root: Path, action: str) -> str | None:
    """None when `action` (commit, push) may run; otherwise the [INT-001] message."""
    if action == "commit":
        content = working_fingerprint(root)
        unchanged = content == commit_fingerprint(root, "HEAD")
    else:
        content = commit_fingerprint(root, "HEAD") or ""
        unchanged = content == commit_fingerprint(root, "@{upstream}")
    if unchanged or content == stamped(root):
        return None
    return (
        f"[{Rule.INT_001.label}] git {action} denied: `make test-integration` has not passed on "
        "this code (src/, tests/, alembic/, pyproject.toml, uv.lock).\n"
        "  Fix: run `make test-integration`; it needs `docker compose up -d`. If docker is not "
        "running, ask the human to start it. Never commit or push without the integration and "
        "e2e tests.\n"
        "  Why: `make check` has no database; code committed on it alone reaches the PR "
        "untested against Postgres, the GCS emulator and the real CLI process."
    )


def main() -> int:
    root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    if sys.argv[1:] == ["write"]:
        write(root)
        return 0
    if len(sys.argv) == 3 and sys.argv[1] == "check" and sys.argv[2] in ("commit", "push"):
        message = allowed(root, sys.argv[2])
        if message:
            print(message)
            return 1
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
