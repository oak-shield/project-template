# Architecture

> Harness · **guide** (feedforward). Every rule below is checked by the sensor named next to it; the full guide/sensor map is in `docs/harness.md`.

This document is the reference for the architecture rules that the harness enforces. Each rule
has an ID. A failing check prints the ID with a Fix and a Why. `make arch` runs every rule.

## Dependency direction

```
                    src/appcontainer.py  (composition root: wires everything)
                               │
        ┌──────────────────────┼───────────────────────┐
        ▼                      ▼                       ▼
  src/modules/example   src/modules/outbox      src/modules/<new>
  container.py           container.py
     │                   public.py  ◀─── any module may import this, and only this
     ▼                      │
  presentation/            ▼
     │                  application/
     ▼                      │
  application/             ▼
     │                    infra/
     ▼
  infra/
        │                      │                       │
        └──────────────────────┼───────────────────────┘
                               ▼
                 src/infra   (shared: database, transports; knows NO module)
                               │
                               ▼
                 src/types   (kernel: Result, ApplicationError, error_handler; imports nothing)
```

Arrows point from importer to imported. Contracts live in `pyproject.toml` under `[tool.importlinter]`:

| Contract id | Rule |
|---|---|
| `kernel-pure` | `src.types` imports nothing from `src.infra`, `src.modules` or `src.config`. |
| `infra-agnostic` | `src.infra` never imports `src.modules`. Modules plug into infra through generic hooks (`register_after_commit`, repository factories), wired in `appcontainer.py`. |
| `modules-independent` | Modules don't import each other, except `src.modules.outbox.public`. |
| `module-layers` | Inside a module: `container > (public) > (presentation) > application > infra`. A layer may import only the layers below it. |

## Partner modules and ELT

Every module declares its role in `src/modules/<m>/__init__.py` (MOD-004):
`ROLE = "partner"` (an external provider: a stock exchange, a government API, a SaaS),
`"application"` (the product's domains: `example`) or `"platform"` (shared machinery: `outbox`).
The template ships no partner module; the rules below apply as soon as one exists (skill
`new-module`). Data from a provider follows **ELT**:

| Step | Where | What |
|---|---|---|
| **Extract** | the provider's **partner module** | fetch from the provider: a file download, an API call |
| **Load** | the partner module, in its own tables | an **ingestion record** (where and when: `<m>_file`, an API batch) and the **raw data** it brought (`<m>_<thing>_row`) |
| **Transform** | the **application modules** | cleaning, standardization, deduplication, "current state", into the domain model |

A partner module has only two kinds of models (ELT-001), marked with the mixins in
`src/infra/database/models/elt.py`:
- **`IngestionRecord`:** one ingestion: a downloaded file, an API call or batch. Not every
  partner has files: an API that returns loose records gets an ingestion per call or batch.
- **`RawRecord`:** the data as the partner delivered it, with a **foreign key to its
  ingestion** (provenance: which file or call it came from, and when).

Raw data rules:
- **The partner's types, no conversion beyond them.** A CSV has no types, so its columns are
  text; an API that returns an integer or a documented date is stored as an integer or a date.
  No trim, no case change, no unit or format change. A format change is a `Failure`, never a
  guess. Checked by tests against approved fixtures/cassettes (the stored value equals the
  delivered one) and by the inferential code reviewer (INF-ELT-001, `docs/review-rules.md`);
  not by a structural sensor, because only the partner's contract knows the type.
- **Append-only** (ELT-002): raw repositories inherit `AppendOnlyWriteRepository` (create,
  add_all; no update or delete). A partner's correction arrives as a new ingestion and is
  resolved in the Transform step. History is a query; nothing is overwritten.
- An ingestion is loaded once (files: a `parsed_at` column plus a unique `(file_id, line_number)`).

How an application module reads a partner's raw data (through the partner's `public.py`, with
an import-linter contract) is decided with the first application module. Until then the
`modules-independent` contract keeps every module from importing another.

## Unit of work and repositories

- **Writes:** inside `async with uow:`, call `uow.get_repository(XWriteRepository)`. Every write
  repository shares the UoW's `AsyncSession`. The transaction commits on a clean exit and rolls
  back on an exception.
- **Reads:** a `XReadRepository` receives `async_sessionmaker` (the read replica) and opens short
  sessions of its own. It is injected straight from the container and never goes through a UoW.
- **Registry:** each module builds a `RepositoryRegistry`. It contains the module's own write
  repositories plus `shared_repositories`, which other modules expose. Today that is only the
  outbox's `TaskOutboxRepository`, built with its dispatcher already injected.
- **After commit:** `register_after_commit(session, callback)` (`src/infra/database/session_info.py`)
  runs `callback` only after a successful commit. If the callback fails, the error is logged and
  the commit is never undone. The outbox uses this to dispatch tasks.

### Deferred work: outbox tasks

- A task is a function decorated with `@task`, **one per file**, in
  `src/modules/<m>/application/tasks/<task name>.py` (TASK-001/002/005). Enqueue it inside the UoW that produced the work, so the data and the task
  commit together or not at all (TASK-004):
  `await uow.get_repository(TaskOutboxRepository).enqueue(fn, payload={...})` (JSON payload;
  ids as `str`).
- A task gets its use case by injection, not by building it:
  `@task` + `@inject`, a parameter `use_case: X = Provide["<module>.<provider>"]`, and the
  tasks package listed in `AppContainer.wiring_config.packages` (TASK-003 checks both). The outbox worker then
  only calls `await fn(**payload)`. Tests pass the use case explicitly.
- A task raises on `Failure` (`ApplicationError`), so the worker records the error and attempts.
- Example: `src/modules/example/application/tasks/note_created.py` (enqueued by
  `CreateNote`; its docstring shows the injection pattern). Today the dispatcher only logs;
  publishing to a queue and the worker are left for each project.

## Adapters behind ports

Anything that speaks an external format or system (HTTP, a bucket, a CSV export) is an
**adapter** in infra, behind a **port**: a `Protocol` in a `ports/protocol.py` next to it, e.g.
`src/infra/transports/http/ports/protocol.py` (implemented by the httpx adapter) or
`src/infra/transports/blob_storage/ports/protocol.py` (the GCS adapter). A module-specific
format (say, a partner's CSV export) follows the same shape inside the module:
`src/modules/<m>/infra/files/ports/protocol.py` with the adapter next to it. The use case
receives the port; `container.py` injects the adapter (UC-003: application never builds one). The format can then change, or be faked in a test,
without touching the use case.

## Presentation: presenters and response models

A use case returns a **response model**: a small frozen dataclass, the use case's contract with
whoever calls it, defined on the use case side, one per file in
`src/modules/<m>/application/responses/<name>.py` (UC-006: a use case file defines only its use
case). A model already in infra (e.g. `NoteModel`) may be returned as is.

A **presenter** turns that outcome into what one channel shows: a CLI line now, JSON for HTTP
later. Presenters live in `src/modules/<m>/presentation/presenters/`, one per command or route,
with one method per outcome (`saved`, `failed`, `unexpected`, ...). Commands and routes only
orchestrate: call the use cases, decide the exit code, hand outcomes to the presenter. Output
(`typer.echo`, `print`) happens only in presenters (PRES-002). Example:
`src/modules/example/presentation/presenters/create_note.py`.

**Echo never replaces the logger** (PRES-003): every presenter method that shows an outcome also
logs it with the module logger. `echo` is for people at the terminal (stdout; errors on stderr);
the log is the operational record, kept and searched (`LOG_LEVEL`, stderr). Levels: success ->
`info`, expected `Failure` -> `warning`, unexpected error -> `error` with `exc_info`. Commands
don't log outcomes themselves: they hand them to the presenter.

## Errors

| Layer | Raises / returns |
|---|---|
| Repository | `RepositoryError` (via `@repository_error_handler`, which wraps `SQLAlchemyError`) |
| Transport | returns `Result`; adapters raise `TransportError` on I/O errors |
| Use case | returns `Result[...]` for expected outcomes; `@error_handler` turns any escaping exception into `ApplicationError` |
| Presentation | handles `Result` and `ApplicationError` only: never discards a `Result`; a CLI exits 1 on `Failure` or `ApplicationError` (PRES-001) |

**Consuming a `Result`** (RES-001): use its methods, never `isinstance(r, Success | Failure)`.

```python
if result.is_failure():
    return Failure(f"...: {result.unwrap_error()}")
value = result.unwrap()
```

`unwrap()` / `unwrap_error()` are typed (`T` / `E`), so mypy strict needs no narrowing. Called
on the wrong variant they raise `UnwrapError`: always check `is_failure()` / `is_success()` first.

## Rules checked by `tests/architecture`

Generated from the rule registry `harness/rules.py` (`make docs`; ARCH-DOC-003 checks it). To
add or change a rule, edit the registry, never this table.

<!-- rules:table (generated by `make docs` from harness/rules.py: do not edit by hand) -->
| ID | Rule | Why |
|---|---|---|
| MOD-001 | Each module has `container.py`, `application/` and `infra/` | Same shape everywhere: predictable for people and agents |
| MOD-002 | Each module container is registered in `AppContainer` | Otherwise its use cases are unreachable |
| MOD-003 | Each module is listed in the `module-layers` contract | Layer rules only cover the listed modules |
| MODEL-001 | A model inherits its module base (`ExampleModel`, ...) | Gives the table prefix and module ownership |
| MODEL-002 | A model is exported in `models/__init__.py`, and its table name starts with the module prefix | `alembic/env.py` imports only the package; an unexported model gets no migrations |
| MODEL-003 | Table prefixes are unique across modules | Prevents table collisions |
| REPO-001 | Public async repository methods use `@repository_error_handler` | No raw `SQLAlchemyError` leaks out |
| REPO-002 | Write repositories are in their module's `repository_map` (or in `repositories`, if shared) | Otherwise `get_repository` fails at runtime |
| REPO-003 | Write repositories take `AsyncSession`; read repositories take `async_sessionmaker` and are never registered in a UoW; `*Write`/`*ReadRepository` names match their base class | Writes are transactional; reads go to the replica |
| REPO-004 | A soft-delete mixin requires a model with `SoftDeleteMixin` | The mixin queries `deleted_at` |
| UC-001 | `perform()` has `@error_handler` | One error type reaches presentation |
| UC-002 | `perform()` is annotated `-> Result[...]` | Expected failures are values |
| UC-003 | `application/` never calls `*Repository(`, `*Transport(`, `*Adapter(`, `*Parser(`, `*Dispatcher(` or `UnitOfWork(` | Keeps use cases testable and inside the UoW |
| UC-004 | Each use case has `tests/unit/modules/<m>/application/test_<file>.py` | Types can't verify behaviour |
| UC-005 | Each use case is a provider in its module container | Otherwise it is unreachable code |
| UC-006 | A use case file defines only its use case class; response models go to `application/responses/<name>.py` | One use case per file; its response models are its contract with presentation |
| CFG-001 | `Settings` fields match `.env.example` (optional ones as `# KEY="default"`) | `.env.example` is the configuration documentation |
| CFG-002 | Importing any `src` module never reads configuration (no app or Settings built at import time; `src.main_api:app` is lazy) | Tests, CI and tools import modules without a `.env` |
| DOC-002 | Every use case has `docs/use-cases/<m>/<file>.md` with a mermaid `sequenceDiagram`, and no diagram outlives its use case | A reader sees the flow and its failure paths without reading the code |
| DOC-003 | `docs/modules/<m>/er.md` and the README index match `make docs` (generated from models and use cases) | A stale generated doc is a lie nobody notices |
| DOC-001 | Every skill, hook, import contract, ARCH rule family and sensor make target appears in `docs/harness.md` | An undocumented control is invisible to whoever steers the harness |
| TASK-001 | `@task` functions live in `application/` | Tasks are use-case entry points |
| TASK-002 | `task_name` resolves back to the function (declared at module level) | The worker imports tasks by name |
| TASK-003 | A task's `Provide["<module>.<provider>"]` resolves in `AppContainer`, and its tasks package is in `AppContainer.wiring_config.packages` | A wrong path or a missing wiring only fails in production, inside the outbox worker |
| TASK-004 | In `application/`, `.enqueue(...)` is called inside `async with <uow>` | The data and its task commit together or not at all (transactional outbox) |
| TASK-005 | One task per file: `application/tasks/<task name>.py`, defining exactly that task | A task is found by its name; its file holds only what it needs |
| RES-001 | Outside `src/types/`, no `isinstance(x, Success \| Failure)`: use `is_success()` / `is_failure()` and `unwrap()` / `unwrap_error()` | One way to consume a `Result`; isinstance couples call sites to the concrete classes |
| MOD-004 | Each module declares `ROLE` (`partner`, `application`, `platform`) in its `__init__.py` | The ELT rules apply by role |
| ELT-001 | In a partner module every model is an `IngestionRecord` or a `RawRecord`, and raw data has a foreign key to an ingestion of the same module | A partner only extracts and loads; provenance of every raw row |
| ELT-002 | Raw data repositories inherit `AppendOnlyWriteRepository` (no update/delete) | Raw data is the record of what the partner said and when |
| PRES-001 | Presentation never discards the `Result` of `await ....perform()` | A failure that only lives in a discarded value is silent: the command exits 0 |
| PRES-002 | `typer.echo` / `print` only in `presentation/presenters/` | Commands orchestrate; presenters own what each channel shows |
| PRES-003 | A presenter method that shows output also logs it (`logger.info/warning/error`) | Echo is for people; the log is the record that is kept. An outcome only echoed is lost |
| TEST-001 | Unit tests (`tests/unit/`) use the fakes in `tests/fakes/`, never `unittest.mock` / `mocker` | Inside-out (classic) TDD tests behaviour through real objects; mocks pin calls between layers and break on every refactor |
| TEST-002 | A fixture (or a top-level conftest function) is defined in one file only | Duplicated fixtures drift apart: a fix to one copy (cleanup, isolation) misses the others |
| RULE-001 | Every rule lives in `harness/rules.py`; each arch rule is asserted by exactly one test named after it, ids are never plaintext, script rules are used by a script | One registry keeps ids, sensors and docs from drifting apart; a typo in a plaintext id fails silently |
<!-- /rules:table -->

## Known debt (it should only shrink)

- **`tests/architecture/known_gaps.py`:** accepted rule violations. An entry whose violation no
  longer exists makes the test fail, so remove it when you fix the violation.
- **`[[tool.mypy.overrides]]`** with `ignore_errors` in `pyproject.toml`: modules that are not yet
  type-clean. Strict mode applies everywhere else. Remove a module from the list once it type-checks.
  - `Result` used to be the biggest item: `is_success()` / `is_failure()` don't narrow the type
    (a `TypeGuard` on a method can't narrow `self`), so mypy rejected `.value` and `.error`.
    `unwrap()` / `unwrap_error()` solve it: move a module to them and take it off the list.
- **ruff `UP046`/`UP047` are ignored:** the generics still use shared `TypeVar`s rather than
  PEP 695 syntax.

## Sensors outside the change lifecycle

`make drift` (vulture: dead code; deptry: dependency hygiene) and `make mutation` (mutmut on
`application/`) run weekly in CI. Their reports are informative and don't block. Act on trends.
