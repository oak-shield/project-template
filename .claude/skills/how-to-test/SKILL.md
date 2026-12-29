---
name: how-to-test
description: How tests are organised here (unit / integration / e2e / architecture), the existing fixtures and fakes, and how to run each. Use before writing or fixing tests.
---

> Harness · **guide** (feedforward, inferential). Checked by: unit + integration + e2e tests, ARCH-UC-004, mutation testing (MUT-001 on PRs, weekly in full). Map: `docs/harness.md`.

# How to test

| Kind | Where | Needs | Run |
|---|---|---|---|
| Architecture | `tests/architecture/` | nothing | `make arch` |
| Unit | `tests/unit/modules/<m>/...` | nothing | `make test-unit` |
| Integration | `tests/integration/modules/<m>/...` | `docker compose up -d`, `.env.test` | `make test-integration` |
| E2E | `tests/e2e/modules/<m>/...` | the same as integration | `make test-integration` |

`asyncio_mode = "auto"`: write `async def test_...` with no marker.

## Test paths mirror `src/`

`tests/<kind>/modules/<m>/<layer>/...` mirrors `src/modules/<m>/<layer>/...` (layer = `infra`,
`application`, `presentation`; presentation also has e2e in `tests/e2e/modules/<m>/`). The revert check (TDD-003)
uses the path to know which layer a test proves, so a test in the wrong folder doesn't count.

## Unit tests: fakes, no I/O, no mocks

Use `tests/fakes/`:
- `FakeUnitOfWork`: `async with` works. `get_repository(T)` returns an in-memory `FakeWriteRepository`.
  `uow.committed` and `uow.rolled_back` record the outcome, and rows are discarded on rollback.
  To inspect state, use `uow.repository(T).rows`.
- `FakeHttpTransport(text=..., status_code=..., fail=...)`, `FakeHttpTransport.from_fixture("<m>/x.json")`
  or `FakeHttpTransport.from_cassette("<m>/cassettes/....yaml", uri_endswith=...)` (replays one
  recorded interaction; a non-2xx status becomes a Failure). `.sent` records each request's
  URL, params and headers, so assert what was asked, not only what came back.
- `CassetteHttpTransport("<m>/cassettes/....yaml")`: replays a whole cassette, answering each
  `get` with the interaction recorded for the same URL and query; an unrecorded request fails
  the test (like `record_mode="none"` in e2e). For flows that make several calls (pagination).
  Pass either fake to the real module transport so the parsing gets tested too. Bodies keep
  their bytes (`response.content` / `.bytes`): a PDF or a zip stays intact.
- `FakeBlobStorage(error=None)`: uploads land in `.blobs[(bucket, path)]`.
- `FakeTaskOutbox` (`tests/fakes/outbox.py`): register it in the UoW
  (`FakeUnitOfWork(repositories={TaskOutboxRepository: outbox})`) and assert `outbox.tasks`.
  `FakeTaskStore` (same file) stands in for the stored tasks the worker reads.
- `FakeContainer` / `FakeUseCase` (`tests/fakes/cli.py`): CLI commands without a database;
  `FakeUseCase(Success(...) | Failure(...), error=...)` records each `perform()` call.
- `FakeSession`: for write repositories. `.added`, `.flushes`, and a real `.info` dict, so
  `register_after_commit` callbacks can be run. `RecordingDispatcher` records outbox dispatches.

No `unittest.mock` / `mocker` in `tests/unit/` (ARCH-TEST-001). If a fake is missing, add it to
`tests/fakes/`.

Assert effects (what was stored, and where), not just `is_success()`. Mutation testing reports
assertions that are missing: `make mutation-diff` mutates only the lines you changed in
`application/` (MUT-001, also on every PR); `make mutation` mutates everything (weekly). Kill a
surviving mutant with the assertion it slips past (the boundary, the other branch, the exact
value). Only a mutant no test could tell apart from the original is marked `# pragma: no mutate`.

## Where fixtures live (ARCH-TEST-002)

Read the conftests before writing a fixture. A new conftest gets its row in the table below in
the same PR (ARCH-DOC-005). Infrastructure (container, database, session,
bucket, CLI runner) lives in a conftest, never in a test file, and each fixture or conftest
helper is defined in **one** file: the conftest at the lowest directory its users share.
A test file keeps only what is its own (a `build()`, an `invoke()`, a small query helper).
Conftests import `src` **inside** the fixtures, never at module level: they load for every
test, and the revert check runs tests against a partly reverted `src/` (an import error there
stops pytest before any test runs).

| Conftest | Offers |
|---|---|
| `tests/conftest.py` (lazy: `src` is imported inside the fixtures) | `settings` (`.env.test`), `container` (tables created per session; dropped after, `alembic_version` included), `database` (engine), `session` (SAVEPOINT rolled back; `container.session_factory` returns it, so a UoW from the container shares it), `storage_client` (GCS emulator), `bucket` (a test bucket on it), `spans` (any test, unit too: the spans finished during the test, `RecordedSpans` with `finished()` / `named(name)`, from a session-wide in-memory TracerProvider in `tests/fakes/otel.py`; OTel allows one global provider per process) |
| `tests/e2e/conftest.py` | `run_cli(*args, cassette=..., env=...)` (real process, vcrpy replay), `run_api(method, path, headers=..., env=...)` (the API served by uvicorn as a real process: the response and its output), `committed` (engine; empties every table after), `app`, `client` (httpx `ASGITransport`), `cli` (Typer in-process) |
| `tests/integration/modules/outbox/application/conftest.py` | `uow_factory`: a UoW with specific repositories |
| `tests/unit/modules/outbox/application/conftest.py` | `store` (`FakeTaskStore`: stored tasks, `due_ids`, `claim`, `mark_*`; `locked` simulates another worker), `uow` (a `FakeUnitOfWork` holding it) |
| `tests/unit/harness/conftest.py` | throwaway git repos for the harness scripts |

## Integration (`tests/integration/`)

Real Postgres through `session`. Required for persistence changes: anything in
`src/modules/<m>/infra/database/` (models, repositories) gets a test in
`tests/integration/modules/<m>/infra/database/` that asserts the stored row (TDD-003). Example:
`tests/integration/modules/example/infra/database/test_note.py`.

## E2E (`tests/e2e/`)

- The real CLI process: `await run_cli("example", "create-note", "--title", "x", cassette=..., env=...)`,
  then verify Postgres (`committed`) and, if the command writes blobs, the GCS emulator
  (`bucket`). Follow `tests/e2e/modules/example/test_create_note_cli.py`.
- For the API, use the `client` fixture (or `app` with committed rows when the route reads the
  replica: `tests/e2e/modules/example/test_notes_api.py`).

## Approved fixtures (`tests/fixtures/<m>/`)

Real external responses, each with a README that gives the origin, date and refresh command.
External HTTP is recorded once as a **vcrpy cassette** (`tests/fixtures/<m>/cassettes/`), the
single source for unit tests (`FakeHttpTransport.from_cassette`) and e2e (replay only,
`record_mode="none"`: tests never reach the real site). Strip cookies and session headers
before committing a cassette. Edited or derived cassettes (e.g. a 503 the site never sent)
are marked as such in the README. Layout: `tests/fixtures/<m>/README.md`, `tests/fixtures/<m>/cassettes/*.yaml`.
When a fixture-based test fails, check whether the external format changed before you
re-approve the fixture.

## Rules

- Behaviour changes and bug fixes follow inside-out red-green-refactor: skill `tdd`. The
  revert check (TDD-001..004) verifies that the changed tests fail without the change, layer
  by layer.
- A bug fix starts with a test that fails because of the bug.
- Never weaken an assertion to make a test pass. Fix the code, or ask.
