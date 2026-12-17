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
make docs                    # regenerate ER diagrams, README index, rules table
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
    presentation/          CLI / API: calls use cases; presenters/ own the output (one per command)
    application/           use cases (class with `perform()`, one per file); responses/: what they return;
                           tasks/<task>.py: one outbox @task per file
    infra/                 database/{models,repositories}, transports
tests/{unit,integration,e2e,architecture}, tests/fakes (test doubles), tests/fixtures (approved data)
harness/rules.py           registry of every computational rule (id, rule, why); scripts/: revert check, docs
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
- Consume a `Result` with `is_failure()` / `unwrap()` / `unwrap_error()`, never `isinstance`. → ARCH-RES-001
- Presentation never discards a `Result`; output (`typer.echo`) only in `presentation/presenters/`,
  and every presenter method also logs the outcome. → ARCH-PRES-001..003
- Each module declares `ROLE` (partner, application, platform). A partner (external provider) only
  extracts and loads: `IngestionRecord` / `RawRecord` models, raw data as delivered and append-only;
  cleaning is the Transform, in application modules. → ARCH-MOD-004, ARCH-ELT-001/002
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
4. Tests: see the `how-to-test` skill. Behaviour changes need a test that fails without the change,
   built inside-out (infra, then application, then presentation; one red-green per layer, fakes
   not mocks): `tdd` skill. → revert check TDD-001..003, ARCH-TEST-001
5. New or changed use case? Write or update its sequence diagram in `docs/use-cases/<m>/` (template
   in the `new-use-case` skill). Changed a model? `make docs` regenerates the ER and the README
   index. → ARCH-DOC-002/003, DOC-004

## Steering the harness

Rules that need judgment (no structural sensor can check them) live in `docs/review-rules.md`
(`INF-*`, checked by the code reviewer on the PR label `code-review`). Respect them while coding.

When the same mistake shows up twice (in review, in a hook failure, or a bug), propose a new
**guide** (the agent didn't know) and/or a **sensor** (it wasn't caught) instead of only fixing it:
a line here or a skill; an import-linter contract (`pyproject.toml`) or a rule in
`tests/architecture/` (registered first in `harness/rules.py`, referenced as `Rule.<ID>`, with a Fix/Why
message; `make docs` regenerates the rules table). Then add it to docs/harness.md
(ARCH-DOC-001 checks the map).
