# project-template

> 🇧🇷 [Leia em português](README.pt-BR.md)

Modular monolith skeleton: Python 3.13, uv, FastAPI + Typer, SQLAlchemy async (Postgres),
dependency-injector, Alembic, Google Cloud Storage, transactional outbox.
It ships with a harness for coding agents: **guides** that steer the agent before it acts and
**sensors** that check its work afterwards (see [Harness engineering](#harness-engineering) below,
`docs/architecture.md` and `docs/harness.md`).

## Harness engineering

This repository was built on the ideas in
[Harness engineering for coding agent users](https://martinfowler.com/articles/harness-engineering.html)
(Birgitta Böckeler, martinfowler.com). In that article, the *harness* is everything around a coding
agent, outside the model, that steers its changes toward a good codebase. It has two goals: the agent
gets it right on the first attempt more often, and it corrects its own mistakes before a human reviews them.

### Guides and sensors

| Concept from the article | How it is applied here |
|---|---|
| **Guides** (feedforward): tell the agent what good looks like *before* it acts | `CLAUDE.md` (commands, layout, golden rules, definition of done; loaded every session), `docs/architecture.md` (each rule and its why), the skills `new-module`, `new-use-case`, `new-migration`, `how-to-test` and `tdd` in `.claude/skills/`, the inferential rule catalog `docs/review-rules.md`, a sequence diagram per use case in `docs/use-cases/`, and a TDD reminder hook (`.claude/hooks/tdd_reminder.py`) before each edit of `src/` |
| **Ambient affordances**: an environment the agent can read and work in easily | the same layout in every module (`container.py`, `presentation/`, `application/`, `infra/`), `Result`/`Failure` in `src/types/`, ports as `Protocol` in `src/infra/**/ports/`, test doubles in `tests/fakes/`, approved fixtures and vcrpy cassettes in `tests/fixtures/`, presenters and response models, and `src/modules/example` as a working reference |
| **Sensors** (feedback): check *after* the agent acts and give it something to fix | ruff, mypy strict, import-linter contracts, architecture rules in `tests/architecture`, unit/integration/e2e tests, the revert check (TDD-001..004: changed tests must fail without the change, layer by layer), the docs check (DOC-004), `alembic check`, a migration round trip in CI, drift checks (vulture + deptry), mutation testing (mutmut: the changed lines on each PR, MUT-001; everything weekly), the integration guard (INT-001: the agent commits and pushes only code the integration tests passed on), and two inferential reviewers on PR labels |
| Sensor output **written for an LLM to read** | every architecture failure prints `[ARCH-<ID>]` (or `[TDD-<ID>]`, `[DOC-004]`) with a **Fix** and a **Why**; import-linter contracts have `broken_contract_guidance`. Every rule id, rule and why lives once, in the registry `harness/rules.py` |
| **Computational vs inferential** | most sensors are computational: deterministic, fast and cheap. Rules that need judgment are inferential: the catalog `docs/review-rules.md` (`INF-*`) is checked by a Claude code reviewer on the PR label `code-review`, and sequence diagrams by a doc reviewer on the label `doc-review`. A general review outside the catalog is still a **gap** (`/code-review` on demand) |
| **Keep quality left**: the cheaper the check, the earlier it runs | **edit**: PostToolUse hook `.claude/hooks/post_edit_ruff.py`. **turn**: Stop hook `.claude/hooks/stop_check.py` runs `make check`, plus `make test-integration` when docker is up, then the revert check and the docs check. **commit**: `.pre-commit-config.yaml`. **PR**: CI `sensors: fast`, `sensors: integration` and `sensors: mutation of the changed lines`. **weekly**: CI `sensors: continuous` (drift + mutation + steering triage) |
| **Maintainability harness** | ruff, mypy strict, vulture/deptry drift |
| **Architecture fitness harness** (fitness functions) | import-linter contracts (`kernel-pure`, `infra-agnostic`, `modules-independent`, `module-layers`) and the ARCH-MOD/MODEL/REPO/UC/RES/PRES/ELT/CFG/TASK/TRANSPORT/TEST/DOC/RULE/STEER/OBS rules |
| **Behaviour harness** | unit tests with fakes, integration and e2e tests against real Postgres and the real CLI process, approved fixtures, the revert check (inside-out TDD, proven per layer), and mutation testing to find assertions the tests don't make |
| **Steering loop**: the human improves the harness | the ledger `docs/steering.md` holds the open incidents (mistakes that escaped their control). When one repeats, the Stop hook makes the agent ask the human: include a guide and/or a sensor, dismiss, or defer. A new rule is registered in `harness/rules.py` (ARCH-RULE-001 checks registry and sensors agree). Every control must be listed in `docs/harness.md`, and ARCH-DOC-001 fails if one is missing |
| **Harnessability / harness templates** | this repository *is* a harness template for a modular CRUD service: strong typing, explicit module boundaries and one composition root (`src/appcontainer.py`) give the sensors something firm to check |

### Guide ↔ sensor pairs

Each rule is taught by a guide and checked by a sensor. A guide with no sensor is never checked.
A sensor with no guide leaves the agent to repeat the same mistake. Some examples:

| Rule | Guide | Sensor |
|---|---|---|
| Modules don't import each other (except `outbox.public`) | `CLAUDE.md`, `docs/architecture.md` | import-linter `modules-independent` |
| A use case uses `@error_handler`, returns `Result`, gets its dependencies injected and has a unit test | skill `new-use-case` | ARCH-UC-001..007 |
| A new module has the standard skeleton and is wired into `AppContainer` | skill `new-module` | ARCH-MOD-001..003, `module-layers` |
| Migrations match the models and can be reversed | skill `new-migration` | `alembic check`, CI round trip |
| Behaviour changes come with a failing-first test, layer by layer | skill `tdd`, hook `tdd_reminder.py` | revert check TDD-001..004 |
| A partner module only extracts and loads raw data, as delivered | `docs/architecture.md`, `docs/review-rules.md` | ARCH-ELT-001/002, INF-ELT-001/002 (code review on label) |

The full map, with every control, when it runs and the known gaps, is in `docs/harness.md`
(`make harness` prints it).

## Starting a new project from this template

1. Copy the repository and rename: `name` in `pyproject.toml` (then `uv lock`), container and
   database names in `docker-compose.yml` and `.github/workflows/ci.yml`, `OTEL_SERVICE_NAME` (`src/config/settings.py`,
   `.env.example`), the names in `observability/` and `scripts/grafana_dashboard.py` (then `make dashboard`), and the first line of `CLAUDE.md`.
2. `cp .env.example .env` (and `.env.test` for integration/e2e) and fill in the values.
3. `uv sync && docker compose up -d && make migrate && make check`.
4. Add your modules with the `new-module` skill, use cases with `new-use-case`.
5. When you no longer need it, delete `src/modules/example` (plus its tests and `tests/e2e/modules/outbox`, which drives it, its entries in
   `src/appcontainer.py` (the provider and its `wiring_config` package), `src/main_cli.py`,
   `src/main_api.py`, the `module-layers` contract and `[tool.mutmut]` in `pyproject.toml`, and
   `docs/use-cases/example/`), run `make docs`, and generate a migration that drops `example_note`.

## The example module

`src/modules/example` shows every layer end to end:

```bash
uv run python -m src.main_cli example create-note --title "hello"   # CLI command (write, UoW)
uv run fastapi dev                                                  # GET /example/notes (read replica)
```

**Outbox demo.** `CreateNote` also enqueues the `note_created` task
(`src/modules/example/application/tasks/note_created.py`) through `TaskOutboxRepository`, in the same
transaction as the note. The task row in `outbox_task_outbox` exists only if the note was
committed, and it is handed to the dispatcher only after the commit:

```bash
docker compose exec postgres psql -U username -d project_template \
  -c "select task_name, payload, processed_at from outbox_task_outbox"
```

The dispatcher (`src/modules/outbox/infra/transport/queue/dispatcher.py`) only logs for now:
publishing to a real queue is left for each project. The worker runs the pending tasks from the table:

```bash
uv run python -m src.main_cli outbox run   # once; --watch keeps draining
```

## Observability

Each CLI command, HTTP request and outbox task is one *flow* with an end2end id (`--end2end-id`,
header `X-End2End-Id`), on every log line and span, and its time is split into db, http, storage,
queue and code. To see it in Grafana (`http://localhost:3000`, dashboard "Flows"):

```bash
docker compose up -d otel-lgtm   # then set OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318
```

Details: [docs/architecture.md](docs/architecture.md#observability).

## Commands

```bash
make check              # lint + mypy + architecture + unit tests (no DB)
make test-integration   # integration + e2e (needs docker compose)
make migration name=".." / make migrate
make mutation-diff      # mutants of the changed lines that the unit tests miss
make steering           # open harness incidents (docs/steering.md)
make harness            # map of guides and sensors
make docs               # regenerate ER diagrams, the README index and the rules table
```

## Documentation

- [Architecture](docs/architecture.md): layers, dependency rules and the why of each rule.
- [Harness](docs/harness.md): the guides and sensors that keep the code in shape.
- [Inferential review rules](docs/review-rules.md): the rules only judgment can check.
- Per module, below: the data model (generated from the models) and a sequence diagram per use
  case (written by hand, kept current by ARCH-DOC-002 and DOC-004).

<!-- docs:index (generated by `make docs`: do not edit by hand) -->
## Modules

### example

- Data model: [ER diagram](docs/modules/example/er.md)
- Use cases:
  - [CreateNote](docs/use-cases/example/create_note.md)
  - [ListNotes](docs/use-cases/example/list_notes.md)

### outbox

- Data model: [ER diagram](docs/modules/outbox/er.md)
- Use cases:
  - [RunPendingTasks](docs/use-cases/outbox/run_pending_tasks.md)
  - [RunTask](docs/use-cases/outbox/run_task.md)

<!-- /docs:index -->
