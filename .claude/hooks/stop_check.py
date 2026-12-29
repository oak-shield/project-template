#!/usr/bin/env python3
"""Harness · **sensor** (feedback, computational) · fires: when Claude stops (Stop hook).

Claude may only finish a turn that touched code when the sensors pass.

1. Skip when the working tree has no relevant changes (pure conversation turns).
2. `make check` (lint, mypy, architecture, unit tests; no database).
3. `make test-integration` too, when the compose Postgres is healthy (it stamps the code for
   INT-001); otherwise a warning: commits and pushes stay denied until it runs.
4. When everything is green: the revert check (scripts/revert_check.py, unit scope): changed
   tests must fail without the change in src/ (TDD red step); then DOC-004
   (scripts/docs.py diff --strict): a changed use case needs its sequence diagram updated.
5. On failure: block the stop and hand Claude the tail of the output.
   After MAX_BLOCKS consecutive blocks, let the turn end and tell the human.
6. Steering, last, also on turns without code changes: an incident of docs/steering.md seen
   twice or more and still `pending` blocks the stop once, so the agent asks the human to
   include a guide/sensor, dismiss or defer it. The human decides, never the agent. Each
   (key, seen) is asked once (.steering_asked), so a turn that can't ask never loops.
"""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

MAX_BLOCKS = 3
TAIL_LINES = 60
RELEVANT = (".py", "pyproject.toml", "uv.lock", ".env.example", "Makefile")
RELEVANT_DIRS = ("alembic/", "src/", "tests/")
REFACTOR_MARKER = ".claude/hooks/.no_behaviour_change"
STEERING_ASKED = ".claude/hooks/.steering_asked"
STEERING_SCRIPT = Path(__file__).resolve().parents[2] / "scripts/steering.py"


def sh(cmd: list[str], cwd: Path, timeout: int = 900) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False
    )


def has_relevant_changes(project: Path) -> bool:
    status = sh(["git", "status", "--porcelain"], project).stdout.splitlines()
    paths = [line[3:].split(" -> ")[-1].strip('"') for line in status]
    return any(p.endswith(RELEVANT) or p.startswith(RELEVANT_DIRS) for p in paths)


def postgres_healthy(project: Path) -> bool:
    try:
        out = sh(["docker", "compose", "ps", "--format", "json", "postgres"], project, 20)
    except (OSError, subprocess.TimeoutExpired):
        return False
    if out.returncode != 0:
        return False
    for line in out.stdout.splitlines():
        try:
            if json.loads(line).get("Health") == "healthy":
                return True
        except json.JSONDecodeError:
            continue
    return False


def tail(text: str) -> str:
    return "\n".join(text.strip().splitlines()[-TAIL_LINES:])


def arch_violations(text: str) -> list[str]:
    """`[ARCH-*]` blocks (rule, location, Fix, Why) from the architecture tests' output."""
    blocks: list[list[str]] = []
    for line in text.splitlines():
        if line.startswith("[ARCH-"):
            blocks.append([line])
        elif blocks and line.startswith("  ") and len(blocks[-1]) < 4:
            blocks[-1].append(line)
    unique = dict.fromkeys("\n".join(b) for b in blocks)
    return list(unique)


def steering_request(project: Path) -> str | None:
    """The decision request for repeated pending incidents not asked yet, or None."""
    ledger = project / "docs/steering.md"
    if not ledger.is_file() or not STEERING_SCRIPT.is_file():
        return None
    spec = importlib.util.spec_from_file_location("steering_script", STEERING_SCRIPT)
    if spec is None or spec.loader is None:
        return None
    steering = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = steering
    spec.loader.exec_module(steering)

    incidents, _ = steering.parse(ledger.read_text())  # format problems: ARCH-STEER-001
    asked_file = project / STEERING_ASKED
    asked = set(asked_file.read_text().split()) if asked_file.is_file() else set()
    waiting = [i for i in steering.awaiting_decision(incidents) if f"{i.key}:{i.seen}" not in asked]
    if not waiting:
        return None
    asked_file.parent.mkdir(parents=True, exist_ok=True)
    asked_file.write_text("\n".join(sorted(asked | {f"{i.key}:{i.seen}" for i in waiting})))
    return steering.decision_request(waiting)


def finish(project: Path, notes: list[str]) -> int:
    """End of a green (or code-free) turn: hand over the steering decisions, if any."""
    request = steering_request(project)
    if request is not None:
        print(json.dumps({"decision": "block", "reason": request}))
    elif notes:
        print(json.dumps({"systemMessage": " ".join(notes)}))
    return 0


def main() -> int:
    payload = json.load(sys.stdin)
    project = Path(payload.get("cwd") or ".")
    counter = project / ".claude/hooks/.stop_attempts"

    if not has_relevant_changes(project):
        # The refactor declaration lives as long as the uncommitted change it describes.
        (project / REFACTOR_MARKER).unlink(missing_ok=True)
        return finish(project, [])

    failures: list[str] = []
    notes: list[str] = []

    check = sh(["make", "-k", "check"], project)  # -k: report every failing gate
    if check.returncode != 0:
        output = check.stdout + check.stderr
        violations = arch_violations(output)
        if violations:
            failures.append("Architecture rule violations:\n\n" + "\n\n".join(violations))
        failures.append(f"$ make -k check (tail)\n{tail(output)}")
    elif postgres_healthy(project):
        integration = sh(["make", "test-integration"], project)
        if integration.returncode != 0:
            failures.append(
                f"$ make test-integration\n{tail(integration.stdout + integration.stderr)}"
            )
    else:
        notes.append(
            "integration/e2e tests skipped: Postgres is not up. Ask the human to run "
            "`docker compose up -d`: until they pass, git commit and push are denied (INT-001)."
        )

    if not failures:
        revert = sh(
            ["uv", "run", "--quiet", "python", "scripts/revert_check.py", "--scope", "unit"],
            project,
        )
        if revert.returncode == 1:
            failures.append(revert.stdout.strip())
        elif revert.stdout.strip():
            notes.append(revert.stdout.strip())

        docs = sh(
            ["uv", "run", "--quiet", "python", "scripts/docs.py", "diff", "--strict"], project
        )
        if docs.returncode == 1:
            failures.append(docs.stdout.strip())
        elif docs.stdout.strip():
            notes.append(docs.stdout.strip())

    if not failures:
        counter.unlink(missing_ok=True)
        return finish(project, notes)

    attempts = int(counter.read_text()) + 1 if counter.exists() else 1
    if attempts > MAX_BLOCKS:
        counter.unlink(missing_ok=True)
        print(
            json.dumps(
                {
                    "systemMessage": f"Harness sensors still failing after {MAX_BLOCKS} attempts; "
                    "letting the turn end. Run `make check` and review."
                }
            )
        )
        return 0

    counter.write_text(str(attempts))
    reason = (
        f"Harness sensors failed (attempt {attempts}/{MAX_BLOCKS}). Fix the problems below "
        "before finishing. [ARCH-*] messages include the fix; don't silence rules or add "
        "known gaps without the user's OK.\n\n" + "\n\n".join(failures)
    )
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
