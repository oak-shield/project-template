---
name: how-to-test
description: How tests are organised here (unit / integration / e2e / architecture), the existing fixtures and fakes, and how to run each. Use before writing or fixing tests.
---

> Harness · **guide** (feedforward, inferential). Checked by: unit + integration + e2e tests, ARCH-UC-004, weekly mutation testing. Map: `docs/harness.md`.

# How to test

| Kind | Where | Needs | Run |
|---|---|---|---|
| Architecture | `tests/architecture/` | nothing | `make arch` |
| Unit | `tests/unit/modules/<m>/...` | nothing | `make test-unit` |
| Integration | `tests/integration/modules/<m>/...` | `docker compose up -d`, `.env.test` | `make test-integration` |
| E2E | `tests/e2e/modules/<m>/...` | the same as integration | `make test-integration` |

`asyncio_mode = "auto"`: write `async def test_...` with no marker.

## Unit tests: fakes, no I/O

Use `tests/fakes/`:
- `FakeUnitOfWork`: `async with` works. `get_repository(T)` returns an in-memory `FakeWriteRepository`.
  `uow.committed` and `uow.rolled_back` record the outcome, and rows are discarded on rollback.
  To inspect state, use `uow.repository(T).rows`.
  `uow.repository(TaskOutboxRepository)` is a `FakeTaskOutbox`: assert enqueued tasks with
  `.enqueued` (see `tests/unit/modules/example/application/test_create_note.py`).
- `FakeHttpTransport(text=..., status_code=..., fail=...)` or `FakeHttpTransport.from_fixture("<m>/...")`.
  Pass it to the real module transport so the parsing gets tested too.
- `FakeBlobStorage(error=None)`: uploads land in `.blobs[(bucket, path)]`.

Assert effects (what was stored, and where), not just `is_success()`. Mutation testing
(`make mutation`) reports assertions that are missing.

## Integration (`tests/integration/conftest.py`)

- `container`: an `AppContainer` on `.env.test`, with tables created and dropped per session.
- `session`: each test runs inside a SAVEPOINT that is rolled back afterwards.
  `container.session_factory` is overridden to return that session, so a UoW built from the
  container shares it.
- To build a UoW with specific repositories, see `tests/integration/modules/outbox/application/conftest.py`.

## E2E (`tests/e2e/`)

- To drive the real CLI process, follow `tests/e2e/modules/example/test_create_note_cli.py`:
  run it with `asyncio.create_subprocess_exec` and verify Postgres (`database` engine fixture).
  If the module calls external sites, point them to a local HTTP server serving `tests/fixtures/`.
  Clean up the committed rows.
- For the API, use the `client` fixture (httpx `ASGITransport`).

## Approved fixtures (`tests/fixtures/<m>/`)

Real external responses, each with a README that gives the origin, date and refresh command.
When a fixture-based test fails, check whether the external format changed before you
re-approve the fixture.

## Rules

- A bug fix starts with a test that fails because of the bug.
- Never weaken an assertion to make a test pass. Fix the code, or ask.
