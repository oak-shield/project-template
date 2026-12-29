---
name: tdd
description: Inside-out red-green-refactor used here for any behaviour change or bug fix (infra, then application, then presentation, one red-green per layer), and how the revert check (TDD-001..004) verifies it. Use before changing behaviour in src/.
---

> Harness · **guide** (feedforward, inferential). Checked by: revert check TDD-001..004, ARCH-TRANSPORT-001 (provider packages)
> (`scripts/revert_check.py`: Stop hook, CI), ARCH-TEST-001, reminder hook `tdd_reminder.py`.
> Map: `docs/harness.md`.

# TDD

For any change of behaviour or bug fix in `src/`. Test kinds, fakes and fixtures: skill `how-to-test`.

## The loop

1. **Red.** Write the test for the behaviour you want, and run only it
   (`uv run pytest path/to/test_x.py -q`). It must fail **for the right reason**: an assertion
   about the behaviour, or an `ImportError` because the code doesn't exist yet. Not a typo, a
   broken fixture or a wrong fake.
2. **Green.** Write the least code that makes it pass.
3. **Refactor.** Clean up with the tests green. Then `make check`.

Assert the effect (the value returned, the row stored, the blob path, the exit code), not
just `is_success()`: a test that would pass on the old code proves nothing.

## Inside-out: one loop per layer, from the inside

We build in the direction of the dependencies (contract `module-layers`): each layer only
imports the ones before it, so it can be finished and proven before the next one exists.

0. **Plan, no code:** write down the use case signature you are heading to
   (`ArchiveNote.perform(note_id) -> Result[NoteModel, str]`). It keeps the infra
   you build limited to what that use case needs (no speculative repository methods).
1. **infra:** transports (with an approved cassette: the real format comes first; one package per
   provider, `infra/transports/http/<provider>/{request,response,transport}.py`, TRANSPORT-001), then
   persistence (`infra/database`: models plus a migration, skill `new-migration`, and
   repositories), which always gets an **integration test** asserting the stored row.
2. **application:** the use case, with the real transports and fakes for I/O.
3. **presentation:** the CLI command or API endpoint.

Each step is its own red, green, refactor. Don't start a layer while the one below has no test.

| Layer | Test (path mirrors `src/`) | Real | Fake | Expected red |
|---|---|---|---|---|
| infra/transports | unit: `tests/unit/modules/<m>/infra/...` | the transport | `FakeHttpTransport` + approved fixture | wrong parsing or format |
| infra/database (models, repositories) | **integration, required**: `tests/integration/modules/<m>/infra/database/...` | Postgres (`session`) | nothing | wrong row stored: column, enum label, constraint |
| application | unit: `tests/unit/modules/<m>/application/...` | use case + real transports | UoW, storage, HTTP (`tests/fakes/`) | wrong effect (row stored, path) |
| presentation | e2e: `tests/e2e/modules/<m>/...` | everything | only the external site | wrong exit code or output |

Fakes, not mocks (ARCH-TEST-001): the classic school. Collaborators are real when cheap,
I/O is a fake from `tests/fakes/`. A missing fake goes to `tests/fakes/`, not into a
`MagicMock`.

## The revert check (what checks you)

At the end of the turn (Stop hook) and on every PR (CI), `scripts/revert_check.py` takes the
tests you changed, runs them against the **old** `src/` (a temporary git worktree; your files
are never touched) and expects at least one to fail.

| Message | Meaning | Fix |
|---|---|---|
| `[TDD-001]` changed tests pass without your change | they don't test it | assert on the new behaviour |
| `[TDD-002]` (CI only) src/ changed, no test changed | untested behaviour change | add a failing-first test, or declare a refactor |
| `[TDD-003]` a layer has no test of its own, or its tests pass without that layer's change | the layer is only proven through the layers above | add or sharpen the test at that layer's path |
| `[TDD-004]` no changed test fails with only that shared file or entrypoint back at the base | it rode along with another proven file | test what changed in that file; an entrypoint through its process (`tests/e2e/`) |

TDD-003 runs per layer: only that layer goes back to the base, and its own tests (by path,
see the table above) must fail. Persistence (`infra/database`) is a layer of its own: only an
integration test under `tests/integration/modules/<m>/infra/database/` proves it, so a unit
test with fakes or an e2e never counts for it. A new feature that doesn't touch persistence
needs no integration test. Only wiring (`appcontainer.py`, `container.py`, `public.py`,
`__init__.py`) needs no test of its own. Shared code (`src/infra/`, `src/types/`,
`src/config/`) and the entrypoints (`src/main_*.py`, `src/cli_utils.py`) are not wiring: they
have behaviour (a log format, an exit code, a middleware). TDD-004 reverts each changed file of
theirs alone and expects some changed test to fail; an entrypoint is proven the way a user
drives it (the CLI process, the API client in `tests/e2e/`).

Locally only unit tests are checked and TDD-003/004 only warn; CI checks unit, integration and
e2e, and TDD-003/004 block.

## Pure refactor (no behaviour change)

No test should fail, so the check would block. Declare it instead of working around it:
- **locally:** write the reason to `.claude/hooks/.no_behaviour_change` (git-ignored). The
  check is skipped and the reason is shown to the human; the Stop hook removes the file once
  the working tree is clean.
- **on the PR:** a commit with the trailer `Refactor: no behaviour change`.

Never use the escape hatch to get past a TDD-001 on a real behaviour change: fix the test, or ask.
