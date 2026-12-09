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

## Errors

| Layer | Raises / returns |
|---|---|
| Repository | `RepositoryError` (via `@repository_error_handler`, which wraps `SQLAlchemyError`) |
| Transport | returns `Result`; adapters raise `TransportError` on I/O errors |
| Use case | returns `Result[...]` for expected outcomes; `@error_handler` turns any escaping exception into `ApplicationError` |
| Presentation | handles `Result` and `ApplicationError` only |

## Rules checked by `tests/architecture`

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
| UC-003 | `application/` never calls `*Repository(`, `*Transport(`, `*Adapter(`, `*Dispatcher(` or `UnitOfWork(` | Keeps use cases testable and inside the UoW |
| UC-004 | Each use case has `tests/unit/modules/<m>/application/test_<file>.py` | Types can't verify behaviour |
| UC-005 | Each use case is a provider in its module container | Otherwise it is unreachable code |
| CFG-001 | `Settings` fields match `.env.example` (optional ones as `# KEY="default"`) | `.env.example` is the configuration documentation |
| CFG-002 | Importing any `src` module never reads configuration (no app or Settings built at import time; `src.main_api:app` is lazy) | Tests, CI and tools import modules without a `.env` |
| DOC-001 | Every skill, hook, import contract, ARCH rule family and sensor make target appears in `docs/harness.md` | An undocumented control is invisible to whoever steers the harness |
| TASK-001 | `@task` functions live in `application/` | Tasks are use-case entry points |
| TASK-002 | `task_name` resolves back to the function (declared at module level) | The worker imports tasks by name |

## Known debt (it should only shrink)

- **`tests/architecture/known_gaps.py`:** accepted rule violations. An entry whose violation no
  longer exists makes the test fail, so remove it when you fix the violation.
- **`[[tool.mypy.overrides]]`** with `ignore_errors` in `pyproject.toml`: modules that are not yet
  type-clean. Strict mode applies everywhere else. Remove a module from the list once it type-checks.
  - The biggest item is `Result`. `is_success()` and `is_failure()` don't narrow the type, so mypy
    rejects `.value` and `.error`. Making them `TypeGuard`s, or using `match`, unlocks most of
    these modules.
- **ruff `UP046`/`UP047` are ignored:** the generics still use shared `TypeVar`s rather than
  PEP 695 syntax.

## Sensors outside the change lifecycle

`make drift` (vulture: dead code; deptry: dependency hygiene) and `make mutation` (mutmut on
`application/`) run weekly in CI. Their reports are informative and don't block. Act on trends.
