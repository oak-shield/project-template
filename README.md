# project-template

Modular monolith skeleton: Python 3.13, uv, FastAPI + Typer, SQLAlchemy async (Postgres),
dependency-injector, Alembic, Google Cloud Storage, transactional outbox.
Ships with an architecture harness (import-linter contracts + `tests/architecture`) and
Claude Code guides (`CLAUDE.md`, `.claude/skills`). See `docs/architecture.md` and `docs/harness.md`.

## Starting a new project from this template

1. Copy the repository and rename: `name` in `pyproject.toml` (then `uv lock`), container and
   database names in `docker-compose.yml` and `.github/workflows/ci.yml`, and the first line of `CLAUDE.md`.
2. `cp .env.example .env` (and `.env.test` for integration/e2e) and fill in the values.
3. `uv sync && docker compose up -d && make migrate && make check`.
4. Add your modules with the `new-module` skill, use cases with `new-use-case`.
5. When you no longer need it, delete `src/modules/example` (plus its tests, its entries in
   `src/appcontainer.py`, `src/main_cli.py`, `src/main_api.py`, the `module-layers` contract
   and `[tool.mutmut]` in `pyproject.toml`) and generate a migration that drops `example_note`.

## The example module

`src/modules/example` shows every layer end to end:

```bash
uv run python -m src.main_cli example create-note --title "hello"   # CLI command (write, UoW)
uv run fastapi dev                                                  # GET /example/notes (read replica)
```

## Commands

```bash
make check              # lint + mypy + architecture + unit tests (no DB)
make test-integration   # integration + e2e (needs docker compose)
make migration name=".." / make migrate
make harness            # map of guides and sensors
```
