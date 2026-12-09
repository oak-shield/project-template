# CLAUDE.md

> Harness · **guide** (feedforward). Map of every guide and sensor: `docs/harness.md` (`make harness`).

Project template. Modular monolith: Python 3.13, uv, FastAPI + Typer,
SQLAlchemy async (Postgres), dependency-injector, Alembic, Google Cloud Storage.

## Commands

```bash
uv sync                      # install (dev + test groups by default)
docker compose up -d         # Postgres + GCS emulator (integration/e2e only)
make check                   # DEFINITION OF DONE: lint + mypy + architecture + unit tests (no DB)
make test-integration        # integration + e2e (needs docker compose)
make format                  # ruff fix + format
make migration name="..."    # autogenerate migration (see new-migration skill)
uv run python -m src.main_cli example create-note --title hi   # CLI
uv run fastapi dev           # API (GET /example/notes)
```

## Layout

```
src/
  appcontainer.py          composition root: the ONLY place that wires modules together
  types/                   kernel, imports nothing: Result/Success/Failure, ApplicationError, error_handler
  infra/                   shared infra, knows no module: database (UoW, base repos, models), transports
  modules/<m>/
    container.py           module DI container (inputs = providers.Dependency())
    public.py              (optional) the only thing other modules may import
    presentation/          CLI / API: calls use cases from the container
    application/           use cases (class with `perform()`), outbox @task functions
    infra/                 database/{models,repositories}, transports
tests/{unit,integration,e2e,architecture}, tests/fakes (test doubles), tests/fixtures (approved data)
```

## Golden rules (details and rationale: docs/architecture.md)

Each rule names the **sensor** that checks it (→).

- A use case's `perform()` is decorated with `@error_handler` and returns `Result[...]`.
  Expected failures are `Failure(...)`, not exceptions. → ARCH-UC-001/002
- Get repositories only through `uow.get_repository(Repo)` inside `async with uow:`; never instantiate
  repositories, transports or adapters in `application/`: inject them via `container.py`. → ARCH-UC-003
- Every public repository method has `@repository_error_handler`. Write repositories take an
  `AsyncSession` and are registered in the module's `repository_map`. Read repositories take
  `async_sessionmaker` (the read replica) and are never registered in a UoW. → ARCH-REPO-001..004
- Models inherit the module base (`ExampleModel`, ...) and are exported in `models/__init__.py`. → ARCH-MODEL-001..003
- Modules never import each other, except `src.modules.outbox.public`. Shared needs are
  injected through `src/appcontainer.py`. → contracts `modules-independent`, `module-layers`
- Every `Settings` field is documented in `.env.example`; nothing reads configuration at import
  time. → ARCH-CFG-001/002

These rules are enforced by `make arch` (import-linter + `tests/architecture`). A failure prints
`[ARCH-<ID>]` with the fix. Follow it, don't work around it, and never add to
`tests/architecture/known_gaps.py` or to the mypy overrides without the user's explicit OK.

## Before saying "done"

1. `make check` is green (sensors; the Stop hook runs it, plus integration when docker is up).
2. Changed a model? Generate and review a migration (`new-migration` skill).
3. New use case or module? Use the `new-use-case` / `new-module` skills.
4. Tests: see the `how-to-test` skill. Behaviour changes need a test that fails without the change.

## Steering the harness

When the same mistake shows up twice (in review, in a hook failure, or a bug), propose a new
**guide** (the agent didn't know) and/or a **sensor** (it wasn't caught) instead of only fixing it:
a line here or a skill; an import-linter contract (`pyproject.toml`) or a rule in
`tests/architecture/` (with an `ARCH-` id and a Fix/Why message). Then add it to docs/harness.md
(ARCH-DOC-001 checks the map).
