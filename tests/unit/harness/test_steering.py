"""scripts/steering.py: the ledger of open harness incidents (docs/steering.md)."""

import importlib.util
import subprocess
import sys
from datetime import date
from types import ModuleType

from tests.unit.harness.conftest import PROJECT_ROOT

SCRIPT = PROJECT_ROOT / "scripts/steering.py"
HEADER = (
    "| Key | Opened | Last seen | Seen | What escaped | Caught by | Proposed control | Decision |\n"
    "|---|---|---|---|---|---|---|---|\n"
)


def _steering() -> ModuleType:
    spec = importlib.util.spec_from_file_location("steering_script", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve their module while being built
    spec.loader.exec_module(module)
    return module


steering = _steering()


def ledger(*rows: str) -> str:
    return (
        "# Steering\n\nintro\n\n<!-- steering:open -->\n"
        + HEADER
        + "".join(f"{row}\n" for row in rows)
        + "<!-- /steering:open -->\n\nafter\n"
    )


def row(key: str = "ci-rerun-stale-sha", **cells: str) -> str:
    values = {
        "opened": "2026-12-01",
        "last_seen": "2026-12-10",
        "seen": "2",
        "escaped": "a re-run reused the old commit",
        "caught_by": "ci",
        "proposed": "guide: update the branch, don't re-run",
        "decision": "pending",
        **cells,
    }
    return (
        "| {} | {opened} | {last_seen} | {seen} | {escaped} | {caught_by} | {proposed} "
        "| {decision} |"
    ).format(key, **values)


class TestParse:
    def test_reads_each_open_incident(self) -> None:
        incidents, problems = steering.parse(ledger(row(), row("env-newline", seen="1")))

        assert problems == []
        assert [i.key for i in incidents] == ["ci-rerun-stale-sha", "env-newline"]
        first = incidents[0]
        assert (first.opened, first.last_seen, first.seen) == (
            date(2026, 12, 1),
            date(2026, 12, 10),
            2,
        )
        assert first.caught_by == "ci"
        assert first.proposed == "guide: update the branch, don't re-run"

    def test_an_empty_ledger_is_fine(self) -> None:
        assert steering.parse(ledger()) == ([], [])

    def test_without_the_markers_is_a_problem(self) -> None:
        _, problems = steering.parse("# Steering\n")

        assert problems == ["the ledger markers <!-- steering:open --> are missing"]

    def test_each_bad_cell_is_reported_with_its_row(self) -> None:
        _, problems = steering.parse(
            ledger(
                row("Not Kebab"),
                row("bad-dates", opened="17/12/2026", last_seen="2026-11-01"),
                row("bad-count", seen="0"),
                row("bad-catcher", caught_by="luck"),
                row("no-control", proposed=" "),
                row("bad-decision", decision="maybe"),
                row("ci-rerun-stale-sha"),
                row("ci-rerun-stale-sha"),
            )
        )

        assert problems == [
            "Not Kebab: key must be kebab-case (a-z, 0-9, -)",
            "bad-dates: Opened must be YYYY-MM-DD",
            "bad-count: Seen must be a whole number of at least 1",
            "bad-catcher: Caught by must be one of ci, human, review, agent",
            "no-control: Proposed control is empty",
            "bad-decision: Decision must be one of pending, approved, deferred",
            "ci-rerun-stale-sha: key appears twice (bump Seen instead)",
        ]

    def test_last_seen_before_opened_is_a_problem(self) -> None:
        _, problems = steering.parse(ledger(row(opened="2026-12-10", last_seen="2026-12-01")))

        assert problems == ["ci-rerun-stale-sha: Last seen is before Opened"]

    def test_a_row_with_missing_cells_is_a_problem(self) -> None:
        _, problems = steering.parse(ledger("| short-row | 2026-12-01 |"))

        assert problems == ["| short-row | 2026-12-01 |: expected 8 cells, got 2"]

    def test_more_open_incidents_than_the_cap_is_a_problem(self) -> None:
        rows = [row(f"incident-{n}") for n in range(steering.MAX_OPEN + 1)]

        _, problems = steering.parse(ledger(*rows))

        assert problems == [
            f"{steering.MAX_OPEN + 1} open incidents, at most {steering.MAX_OPEN}: triage first "
            "(resolve into a guide or sensor, or dismiss, deleting the row)"
        ]


class TestAwaitingDecision:
    def test_only_repeated_pending_incidents_wait_for_the_human(self) -> None:
        incidents, _ = steering.parse(
            ledger(
                row("once", seen="1"),
                row("twice", seen="2"),
                row("often", seen="5"),
                row("approved-already", seen="3", decision="approved"),
                row("put-off", seen="2", decision="deferred"),
            )
        )

        assert [i.key for i in steering.awaiting_decision(incidents)] == ["twice", "often"]

    def test_the_request_lists_each_incident_and_the_human_options(self) -> None:
        incidents, _ = steering.parse(ledger(row("twice", seen="2")))

        request = steering.decision_request(steering.awaiting_decision(incidents))

        assert "twice (seen 2x): a re-run reused the old commit" in request
        assert "proposed: guide: update the branch, don't re-run" in request
        assert "AskUserQuestion" in request
        for option in ("Include the guide/sensor", "Dismiss", "Defer"):
            assert option in request


class TestTriage:
    def test_lists_oldest_first_and_flags_stale_ones(self) -> None:
        incidents, _ = steering.parse(
            ledger(
                row("recent", opened="2026-12-10", last_seen="2026-12-10", seen="1"),
                row("old", opened="2026-10-01", last_seen="2026-12-05"),
            )
        )

        lines = steering.triage(incidents, today=date(2026, 12, 17))

        assert lines == [
            "STALE old: open 77 days, seen 2x (caught by ci) -> guide: update the branch, "
            "don't re-run",
            "      recent: open 7 days, seen 1x (caught by ci) -> guide: update the branch, "
            "don't re-run",
        ]

    def test_cli_prints_the_triage_of_the_real_ledger_and_exits_0(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "triage", "--today", "2026-12-17"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )

        assert result.returncode == 0, result.stderr
        assert "open incident" in result.stdout
