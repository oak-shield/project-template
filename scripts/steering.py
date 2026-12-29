#!/usr/bin/env python3
"""Harness · the steering ledger: the harness incidents still open (docs/steering.md).

An incident is a mistake that escaped the control meant to stop it. It stays in the ledger
only while it is open:
- it leaves when it becomes a guide or a sensor, or is dismissed with a reason. The row is
  deleted in that PR, and `git log -p docs/steering.md` is the archive;
- a repeat bumps `Seen` and `Last seen` of its row (the key) instead of adding one, and sets
  `Decision` back to `pending`;
- the human decides, never the agent: from `Seen` ASK_FROM on, a `pending` incident is put to
  the human at the end of the turn (Stop hook): include the guide/sensor (`approved`), dismiss
  (the row is deleted) or defer (`deferred`, asked again on the next repeat);
- at most MAX_OPEN rows (ARCH-STEER-001, in `make check`); rows open longer than STALE_DAYS
  are flagged by `make steering` (weekly, informative) for triage.

    scripts/steering.py triage [--today YYYY-MM-DD]   # open incidents, oldest first
"""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "docs/steering.md"
START, END = "<!-- steering:open -->", "<!-- /steering:open -->"
MAX_OPEN = 10
STALE_DAYS = 30
CAUGHT_BY = ("ci", "human", "review", "agent")
DECISIONS = ("pending", "approved", "deferred")
ASK_FROM = 2
COLUMNS = (
    "Key",
    "Opened",
    "Last seen",
    "Seen",
    "What escaped",
    "Caught by",
    "Proposed control",
    "Decision",
)
KEY = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


@dataclass(frozen=True)
class Incident:
    key: str
    opened: date
    last_seen: date
    seen: int
    escaped: str
    caught_by: str
    proposed: str
    decision: str


def _day(value: str) -> date | None:
    try:
        return date.fromisoformat(value) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) else None
    except ValueError:
        return None


def _rows(text: str) -> list[str] | None:
    """Table rows between the markers, header and separator excluded; None without markers."""
    if START not in text or END not in text:
        return None
    block = text.split(START, 1)[1].split(END, 1)[0]
    lines = [line.strip() for line in block.splitlines() if line.strip().startswith("|")]
    return lines[2:]  # [0] header, [1] |---|


def _incident(line: str, seen_keys: set[str]) -> tuple[Incident | None, list[str]]:
    cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
    if len(cells) != len(COLUMNS):
        return None, [f"{line}: expected {len(COLUMNS)} cells, got {len(cells)}"]
    key, opened, last_seen, seen, escaped, caught_by, proposed, decision = cells
    problems = []
    if not KEY.match(key):
        problems.append(f"{key}: key must be kebab-case (a-z, 0-9, -)")
    elif key in seen_keys:
        problems.append(f"{key}: key appears twice (bump Seen instead)")
    opened_day, last_day = _day(opened), _day(last_seen)
    if opened_day is None:
        problems.append(f"{key}: Opened must be YYYY-MM-DD")
    if last_day is None:
        problems.append(f"{key}: Last seen must be YYYY-MM-DD")
    if opened_day and last_day and last_day < opened_day:
        problems.append(f"{key}: Last seen is before Opened")
    if not seen.isdigit() or int(seen) < 1:
        problems.append(f"{key}: Seen must be a whole number of at least 1")
    if caught_by not in CAUGHT_BY:
        problems.append(f"{key}: Caught by must be one of {', '.join(CAUGHT_BY)}")
    if not escaped:
        problems.append(f"{key}: What escaped is empty")
    if not proposed:
        problems.append(f"{key}: Proposed control is empty")
    if decision not in DECISIONS:
        problems.append(f"{key}: Decision must be one of {', '.join(DECISIONS)}")
    if problems or opened_day is None or last_day is None:
        return None, problems
    incident = Incident(
        key, opened_day, last_day, int(seen), escaped, caught_by, proposed, decision
    )
    return incident, []


def parse(text: str) -> tuple[list[Incident], list[str]]:
    """The open incidents and every problem with the ledger (format, duplicates, the cap)."""
    rows = _rows(text)
    if rows is None:
        return [], [f"the ledger markers {START} are missing"]
    incidents: list[Incident] = []
    problems: list[str] = []
    keys: set[str] = set()
    for line in rows:
        incident, found = _incident(line, keys)
        problems += found
        keys.add(line.strip().strip("|").split("|")[0].strip())
        if incident is not None:
            incidents.append(incident)
    if len(rows) > MAX_OPEN:
        problems.append(
            f"{len(rows)} open incidents, at most {MAX_OPEN}: triage first "
            "(resolve into a guide or sensor, or dismiss, deleting the row)"
        )
    return incidents, problems


def awaiting_decision(incidents: list[Incident]) -> list[Incident]:
    """Incidents seen ASK_FROM times or more that the human hasn't decided on."""
    return [i for i in incidents if i.seen >= ASK_FROM and i.decision == "pending"]


def decision_request(incidents: list[Incident]) -> str:
    """What the Stop hook hands the agent: ask the human, one question per incident."""
    listed = "\n".join(
        f"- {i.key} (seen {i.seen}x): {i.escaped}\n  proposed: {i.proposed}" for i in incidents
    )
    return (
        "Steering: these harness incidents repeated and wait for the human's decision "
        "(docs/steering.md). Don't build or dismiss anything yourself. Ask the human with "
        "AskUserQuestion, one question per incident, with these options:\n"
        "1. Include the guide/sensor: set Decision to `approved`; the control is built in a "
        "PR, which deletes the row (`Steering: <key> resolved by ...`).\n"
        "2. Dismiss: delete the row; the reason goes in the commit "
        "(`Steering: <key> dismissed: ...`).\n"
        "3. Defer: set Decision to `deferred`; it is asked again on the next repeat.\n"
        "Then update docs/steering.md with the answer.\n\n" + listed
    )


def triage(incidents: list[Incident], today: date) -> list[str]:
    """One line per incident, oldest first; STALE when open longer than STALE_DAYS."""
    lines = []
    for incident in sorted(incidents, key=lambda i: (i.opened, i.key)):
        age = (today - incident.opened).days
        flag = "STALE " if age > STALE_DAYS else "      "
        lines.append(
            f"{flag}{incident.key}: open {age} days, seen {incident.seen}x "
            f"(caught by {incident.caught_by}) -> {incident.proposed}"
            + (f" [{incident.decision}]" if incident.decision != "pending" else "")
        )
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    triage_cmd = sub.add_parser("triage", help="open incidents, oldest first")
    triage_cmd.add_argument("--today", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()

    incidents, problems = parse(LEDGER.read_text())
    for problem in problems:
        print(f"ledger problem: {problem}")
    stale = sum(1 for i in incidents if (args.today - i.opened).days > STALE_DAYS)
    print(f"{len(incidents)} open incident(s), {stale} stale (> {STALE_DAYS} days): {LEDGER.name}")
    for line in triage(incidents, args.today):
        print(line)
    return 0  # informative: the cap and the format block in `make check` (ARCH-STEER-001)


if __name__ == "__main__":
    raise SystemExit(main())
