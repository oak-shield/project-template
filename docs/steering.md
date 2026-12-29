# Steering ledger: harness incidents still open

> Harness · **guide** (feedforward) + ledger. Checked by: ARCH-STEER-001 (format and cap, in
> `make check`), the Stop hook (repeated incidents go to the human), `make steering` (age,
> weekly, informative). Map: `docs/harness.md`.

The steering loop makes the harness better with use. Each mistake that **escaped** the control
meant to stop it is an **incident**. It becomes a guide (the agent didn't know) or a sensor
(nothing caught it). This file is the queue of incidents that haven't been turned into a control
yet. Without it, "the same mistake twice" can't be checked, because nobody remembers the first
time.

## When to log an incident (triggers)

Log it on the **first** occurrence when it cost human time or crossed a lifecycle step:

| Trigger | Example |
|---|---|
| CI red after local green | a check passes locally and fails in the PR |
| A human or the inferential review caught it | a review comment, a correction in chat |
| A sensor gave a false positive | a rule fails on correct code |
| The agent said something wrong about the project, tools or harness | "a re-run picks up main" |

Anything else (a sensor catching a mistake during the turn) is the harness **working**. It is
not an incident. A repeat of a logged mistake always counts: bump its row's `Seen` and
`Last seen`, and set `Decision` back to `pending`.

## Who decides: the human

The agent logs and counts. It never builds or dismisses a control on its own. From `Seen` 2 on,
a `pending` incident blocks the end of the turn once (the Stop hook). The agent then asks the
human (AskUserQuestion), one question per incident:

1. **Include the guide/sensor:** `Decision` becomes `approved`. The control is built in a PR,
   which deletes the row.
2. **Dismiss:** the row is deleted, with the reason in the commit.
3. **Defer:** `Decision` becomes `deferred`. It is asked again on the next repeat.

Each occurrence is asked once (`.claude/hooks/.steering_asked`, git-ignored), so a turn that
can't ask never loops.

## How it stays small

- **Only open incidents live here.** When the control lands, or the incident is dismissed with a
  reason, **delete the row in that PR**. Write `Steering: <key> resolved by <control>` (or
  `dismissed: <reason>`) in the commit message. `git log -p docs/steering.md` is the archive.
- **One row per mistake.** A repeat bumps the row (its key), never adds a row.
- **At most 10 open** (ARCH-STEER-001 fails `make check` beyond that): to open the 11th,
  triage first.
- **Age:** `make steering` (weekly CI, informative) lists incidents oldest first. Ones open more
  than 30 days are flagged `STALE`. Resolve them, or dismiss them as one-offs.

Columns:
- `Key`: kebab-case, stable.
- `Opened` / `Last seen`: dates as `YYYY-MM-DD`.
- `Seen`: how many times it happened.
- `Caught by`: one of `ci`, `human`, `review`, `agent`.
- `Proposed control`: a guide, a sensor, or "dismiss?".
- `Decision`: `pending` (not decided, or repeated since), `approved` (the human asked for the
  control) or `deferred` (asked again on the next repeat). A dismissed incident has no row.

<!-- steering:open -->
| Key | Opened | Last seen | Seen | What escaped | Caught by | Proposed control | Decision |
|---|---|---|---|---|---|---|---|
| mutation-diff-flaky-timeout | 2026-12-29 | 2026-12-29 | 1 | `test_lines_the_change_did_not_touch_are_not_mutated` failed once in `make check -j4` and passed in the runs around it: mutmut reported a killable mutant (`2 / x`) as `timeout`. Its limit is fixed at 10x the baseline, short for a tiny suite; machine load is the likely cause, not proven | agent | sensor: `scripts/mutation_diff.py` runs a timed-out mutant again before reporting it, or `--strict` fails only on survivors | pending |
<!-- /steering:open -->
