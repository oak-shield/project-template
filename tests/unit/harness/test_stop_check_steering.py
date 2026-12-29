""".claude/hooks/stop_check.py, steering: a repeated incident waits for the human's decision.

When the ledger holds an incident seen twice or more and still `pending`, the Stop hook asks
the agent to put the choice to the human (include a guide/sensor, dismiss, defer): once per
occurrence, so a turn that can't ask never loops.
"""

import json
import subprocess
import sys

from tests.unit.harness.conftest import PROJECT_ROOT, Repo

HOOK = PROJECT_ROOT / ".claude/hooks/stop_check.py"
HEADER = (
    "| Key | Opened | Last seen | Seen | What escaped | Caught by | Proposed control | Decision |\n"
    "|---|---|---|---|---|---|---|---|\n"
)


def ledger(repo: Repo, *rows: tuple[str, int, str]) -> None:
    lines = "".join(
        f"| {key} | 2026-12-01 | 2026-12-10 | {seen} | it escaped | ci | a guide | {decision} |\n"
        for key, seen, decision in rows
    )
    repo.write(
        "docs/steering.md",
        f"# Steering\n\n<!-- steering:open -->\n{HEADER}{lines}<!-- /steering:open -->\n",
    )
    repo.commit("ledger")  # a clean tree: the code sensors have nothing to check


def stop(repo: Repo) -> dict[str, str]:
    result = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps({"cwd": str(repo.root)}),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout) if result.stdout.strip() else {}


def test_a_repeated_pending_incident_asks_for_the_human_decision(repo: Repo) -> None:
    ledger(repo, ("ci-rerun", 2, "pending"), ("one-off", 1, "pending"))

    answer = stop(repo)

    assert answer["decision"] == "block"
    assert "ci-rerun (seen 2x)" in answer["reason"]
    assert "one-off" not in answer["reason"]
    assert "AskUserQuestion" in answer["reason"]


def test_it_asks_once_per_occurrence(repo: Repo) -> None:
    ledger(repo, ("ci-rerun", 2, "pending"))
    stop(repo)

    assert stop(repo) == {}


def test_a_new_occurrence_asks_again(repo: Repo) -> None:
    ledger(repo, ("ci-rerun", 2, "pending"))
    stop(repo)
    ledger(repo, ("ci-rerun", 3, "pending"))

    assert stop(repo)["decision"] == "block"


def test_decided_or_single_incidents_do_not_ask(repo: Repo) -> None:
    ledger(repo, ("approved", 3, "approved"), ("deferred", 2, "deferred"), ("once", 1, "pending"))

    assert stop(repo) == {}


def test_without_a_ledger_nothing_happens(repo: Repo) -> None:
    assert stop(repo) == {}
