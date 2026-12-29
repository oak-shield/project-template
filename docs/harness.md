# Harness map: guides and sensors

The harness is everything around the coding agent (and us) that steers changes toward a good
codebase. It follows
[Harness engineering for coding agent users](https://martinfowler.com/articles/harness-engineering.html).
This page lists every control in this repository, so it is always clear which ones **guide**
and which ones **sense**.

## The model

- **Guide (feedforward):** tells the agent what good looks like *before* it acts, so the first
  attempt is more likely right. Examples: CLAUDE.md, docs, skills.
- **Sensor (feedback):** checks *after* the agent acts and hands back a fix, so it can correct
  itself before a human reviews. Examples: linters, types, tests, architecture rules.
- **Computational vs inferential:** computational controls are deterministic, fast and cheap
  (tools, tests). Inferential ones rely on an LLM's judgment and are richer but slower and
  non-deterministic.
- **Keep quality left:** the cheaper the sensor, the earlier it runs. Per edit, then end of
  turn, commit, PR, and weekly.
- **Pairs:** a rule should have both a guide and a sensor. A guide without a sensor is never
  checked; a sensor without a guide makes the agent repeat the same mistake.
- **Steering:** when a mistake shows up twice, add or sharpen a control (see the last section).

<!-- harness:map -->
## Guides (feedforward)

| Guide | Kind | When the agent uses it | Where |
|---|---|---|---|
| Project instructions: commands, layout, golden rules, definition of done | inferential | every session (auto-loaded) | `CLAUDE.md` |
| Architecture rules, dependency direction, every ARCH rule with its why | inferential | on demand, and linked from sensor messages | `docs/architecture.md` |
| This map | inferential | when changing the harness | `docs/harness.md` |
| Steering ledger: the open harness incidents (mistakes that escaped their control), the first-time triggers, who decides (the human) and how rows leave | inferential | when a mistake escapes; before logging one (one row per mistake) | `docs/steering.md`, `CLAUDE.md` (Steering) |
| Steering decision request: a repeated, still `pending` incident blocks the end of the turn once, so the agent asks the human to include a guide/sensor, dismiss or defer | computational | end of turn (Stop hook `stop_check.py`, after the sensors) | `.claude/hooks/stop_check.py`, `scripts/steering.py` |
| Skill `new-module` (template for a module) | inferential + templates | creating a module | `.claude/skills/new-module/` |
| Skill `new-use-case` | inferential + templates | adding a use case | `.claude/skills/new-use-case/` |
| Skill `new-migration` | inferential | changing a model | `.claude/skills/new-migration/` |
| Skill `how-to-test` | inferential | writing or fixing tests | `.claude/skills/how-to-test/` |
| Skill `tdd` (inside-out red, green, refactor per layer; the revert check and its escape hatch) | inferential | changing behaviour in `src/` | `.claude/skills/tdd/` |
| TDD reminder: before editing `src/`, a non-blocking nudge when no test changed yet, or when a lower layer of the module changed without its own test (inside-out) | computational | before each Edit/Write (PreToolUse hook `tdd_reminder.py`) | `.claude/hooks/tdd_reminder.py` |
| Inferential rule catalog: the rules only judgment can check, each with ID, scope, violation, fix and why | inferential | writing code in a rule's scope; read by the code reviewer | `docs/review-rules.md` |
| Module docs: a hand-written sequence diagram per use case, a generated ER diagram per module, both indexed in the README (`make docs`) | inferential + generated | writing or changing a use case or a model | `docs/use-cases/`, `docs/modules/`, `README.md`, `scripts/docs.py` |
| Ambient affordances: fixed module layout, `Result`, ports as `Protocol`, test fakes, approved fixtures and vcrpy cassettes | computational | while writing code | `src/modules/*`, `src/types/`, `src/infra/**/ports/`, `tests/fakes/`, `tests/fixtures/` |

## Sensors (feedback)

When a sensor runs:
- **edit:** after each Edit/Write, via the PostToolUse hook `post_edit_ruff.py`;
- **turn:** when the agent stops, via the Stop hook `stop_check.py` (`make -k check`, plus
  `make test-integration` if docker is up, then the revert check on unit tests; last, the
  steering decisions waiting for the human);
- **commit:** pre-commit;
- **PR:** CI `sensors: fast`, `sensors: integration` and `sensors: mutation of the changed lines`;
- **weekly:** CI `sensors: continuous`, informative.

| Sensor | Kind | What it catches | edit | turn | commit | PR | weekly | Run it |
|---|---|---|:-:|:-:|:-:|:-:|:-:|---|
| ruff (lint + format) | computational | style, bugs, `print` | ✓ | ✓ | ✓ | ✓ | | `make lint` |
| mypy strict | computational | type errors (overrides list = typing debt) | | ✓ | ✓ | ✓ | | `make typecheck` |
| import-linter contracts `kernel-pure`, `infra-agnostic`, `modules-independent`, `module-layers` | computational | forbidden imports between layers and modules | | ✓ | ✓ | ✓ | | `make arch` |
| Architecture rules `tests/architecture` (ARCH-MOD, MODEL, REPO, UC, RES, PRES, ELT, CFG, TASK, TRANSPORT, TEST, DOC, RULE, STEER, OBS) | computational | structural conventions the imports can't express | | ✓ | ✓ | ✓ | | `make arch` |
| Unit tests | computational | use case behaviour with fakes | | ✓ | | ✓ | | `make test-unit` |
| Revert check TDD-001..004 (`scripts/revert_check.py`) | computational | changed tests that pass without the change in `src/` (TDD red step); per changed file of shared code or an entrypoint, no test failing without that file alone (TDD-004: warns locally, blocks on PRs); per layer, a changed layer without its own failing test, persistence (`infra/database`) proven only by integration tests (TDD-003: warns locally, blocks on PRs); on PRs also `src/` changes with no test | | ✓ | | ✓ | | `make revert-check` |
| Docs check DOC-004 (`scripts/docs.py diff`) | computational | a use case changed but its sequence diagram didn't (turn: blocks, `--strict`; PR: blocks) | | ✓ | | ✓ | | `make docs-check` |
| Integration guard INT-001 (`scripts/integration_stamp.py`, PreToolUse hook `integration_guard.py`) | computational | the agent's `git commit` / `git push` of code that `make test-integration` never passed on (it stamps what it tested; docs-only changes pass) | | | ✓† | | | `make test-integration` |
| Integration + e2e (approved fixtures) | computational | real Postgres, GCS emulator, real CLI process | | ✓* | | ✓ | | `make test-integration` |
| `alembic check` | computational | models drifting from migrations | | | ✓ | ✓ | | pre-commit / CI |
| Migrations round trip | computational | irreversible downgrades | | | | ✓ | | CI |
| Drift: vulture + deptry | computational | dead code, unused or missing dependencies | | | | | ✓ | `make drift` |
| Mutation diff MUT-001 (`scripts/mutation_diff.py`, mutmut `--use-patch-file`) | computational | mutants of the lines a change adds or modifies in the mutated paths that the unit tests don't kill (informative: reports, never blocks; `--strict` blocks) | | | | ✓ | | `make mutation-diff` |
| Mutation: mutmut | computational | assertions the tests don't make, in all of the mutated paths | | | | | ✓ | `make mutation` |
| Steering triage (`scripts/steering.py`) | computational | open incidents left untriaged: oldest first, `STALE` past 30 days | | | | | ✓ | `make steering` |
| Doc review (`.github/workflows/doc-review.yml`) | inferential | a sequence diagram that no longer matches its use case (participants, call order, failure paths) | | | | on label `doc-review` | | add the label to the PR |
| Code review (`.github/workflows/code-review.yml`) | inferential | violations of the rule catalog `docs/review-rules.md` (`INF-*`), with file:line and fix | | | | on label `code-review` | | add the label to the PR |
| Inferential review, general | inferential | semantic issues outside the catalog: over-engineering, wrong intent | | | | | | **gap**: only `/code-review` on demand; recurring findings become `INF-*` rules |

\* only when the compose Postgres is healthy; otherwise the hook warns.
† the agent's commits and pushes only (a PreToolUse hook on Bash); a human's own shell is not affected.

## Guide ↔ sensor pairs

| Rule | Guide (taught in) | Sensor (checked by) |
|---|---|---|
| Modules don't import each other (except `outbox.public`) | `CLAUDE.md`, `docs/architecture.md` | contract `modules-independent` |
| Layers inside a module go one way | `docs/architecture.md`, skill `new-module` | contract `module-layers`, ARCH-MOD-003 |
| Shared infra knows no module; kernel imports nothing | `docs/architecture.md` | contracts `infra-agnostic`, `kernel-pure` |
| Module skeleton, container registered | skill `new-module` | ARCH-MOD-001, ARCH-MOD-002 |
| Models: module base, exported, prefixed, unique prefix | `CLAUDE.md`, skill `new-module` | ARCH-MODEL-001..003 |
| Repositories: error handler, registered, read vs write, soft delete | `CLAUDE.md`, `docs/architecture.md` | ARCH-REPO-001..004 |
| Use case: `@error_handler`, `Result`, injected deps, unit test, provided | skill `new-use-case`, `CLAUDE.md` | ARCH-UC-001..005 |
| A use case is a package `application/<name>/` (`use_case.py`, `response.py`, re-exported by `__init__.py`); no `application/responses/` | skill `new-use-case`, `CLAUDE.md`, `docs/architecture.md` (Presentation) | ARCH-UC-006, ARCH-UC-007 |
| Settings documented; no config read at import | `CLAUDE.md` | ARCH-CFG-001, ARCH-CFG-002 |
| An HTTP provider is a package `infra/transports/http/<provider>/` (`transport.py`, `request.py`, `response.py`, re-exported by `__init__.py`) | `docs/architecture.md` (Adapters behind ports), `CLAUDE.md`, skill `tdd` | ARCH-TRANSPORT-001 |
| Outbox tasks live in `application/` and are importable | `docs/architecture.md` | ARCH-TASK-001, ARCH-TASK-002 |
| A task's parameters are JSON types (the payload is JSON) | `docs/architecture.md` (Deferred work) | ARCH-TASK-006 |
| An outbox task is idempotent (delivery is at least once) | `docs/architecture.md` (Deferred work), `docs/review-rules.md` | INF-TASK-001 (code review on label) |
| A task's injected use cases resolve in the container (wired module, existing provider) | `docs/architecture.md` (Deferred work), skill `new-use-case` | ARCH-TASK-003 |
| One task per file: `application/tasks/<task>.py` | `docs/architecture.md` (Deferred work), skill `new-use-case`, `CLAUDE.md` | ARCH-TASK-005 |
| A task is enqueued in the same UoW as the data it is about | `docs/architecture.md` (Deferred work), skill `new-use-case` | ARCH-TASK-004 |
| Every use case has a sequence diagram; generated docs (ER, README index) are current | skill `new-use-case`, `CLAUDE.md`, `make docs` | ARCH-DOC-002, ARCH-DOC-003 |
| A changed use case updates its diagram, and the diagram matches the code | skill `new-use-case`, `CLAUDE.md` | DOC-004 (turn + PR), doc review on label `doc-review` (inferential) |
| Each module declares its role (partner, application, platform) | `CLAUDE.md`, skill `new-module`, `docs/architecture.md` | ARCH-MOD-004 |
| A partner module only Extracts and Loads: ingestion + raw models, raw data with provenance and append-only | `docs/architecture.md` (Partner modules and ELT), `src/infra/database/models/elt.py`, skill `new-module` | ARCH-ELT-001, ARCH-ELT-002 |
| Raw data keeps the partner's types (no conversion beyond the partner's contract) | `docs/architecture.md` (Partner modules and ELT), `docs/review-rules.md` | tests against approved fixtures/cassettes; INF-ELT-001 (code review on label) |
| No cleaning in a partner's Load | `docs/architecture.md` (Partner modules and ELT), `docs/review-rules.md` | INF-ELT-002 (code review on label) |
| The guides grow with the code: every conftest is in the `how-to-test` table, every `src/infra/` package is in `docs/architecture.md`, in the PR that adds it | `CLAUDE.md` (Before saying done), skill `how-to-test` | ARCH-DOC-005 |
| Every inferential rule is on this map | `docs/review-rules.md` | ARCH-DOC-001 |
| Every computational rule lives in the registry `harness/rules.py` (id, rule, why); sensors use `Rule.<ID>`, never a plaintext id; one test per rule; the rules table is generated | `harness/rules.py` docstring, `docs/architecture.md`, this page (steering) | ARCH-RULE-001, ARCH-DOC-003 |
| Every control is on this map | this page | ARCH-DOC-001 |
| An escaped mistake is logged once (a repeat bumps its row), and the ledger stays a small queue: rows leave when resolved or dismissed | `docs/steering.md`, `CLAUDE.md` (Steering) | ARCH-STEER-001 (format, at most 10 open), `make steering` (age, weekly) |
| The human decides each repeated incident (include, dismiss, defer); the agent never builds or dismisses a control on its own | `docs/steering.md` (Who decides), `CLAUDE.md` (Steering) | Stop hook decision request (asks once per occurrence) |
| Code is committed and pushed only after the integration and e2e tests passed on it; docker down means asking the human, never skipping | `CLAUDE.md` (Before saying done), Stop hook note | INT-001 (hook `integration_guard.py`) |
| Migrations match models and are reversible | skill `new-migration` | `alembic check`, CI round trip |
| Behaviour changes come with a failing-first test | skill `tdd`, skill `how-to-test`, `CLAUDE.md`, reminder hook `tdd_reminder.py` | revert check TDD-001/002 (turn: unit; PR: all), mutation of the changed lines MUT-001 (PR, informative), mutation (weekly) |
| Inside-out: each changed layer is proven by its own tests, at the path that mirrors it; persistence changes get an integration test | skill `tdd`, skills `new-use-case` / `new-module`, reminder hook `tdd_reminder.py` | revert check TDD-003 (turn: warns; PR: blocks) |
| Shared code and entrypoints are behaviour, not wiring: each changed file is proven on its own | skill `tdd` (The revert check) | revert check TDD-004 (turn: warns; PR: blocks) |
| A `Result` is consumed with `is_failure()` / `unwrap()` / `unwrap_error()`, never `isinstance` | `docs/architecture.md` (Errors), skill `new-use-case`, `src/types/result.py` docstring | ARCH-RES-001 |
| Echo never replaces the logger: presenters log every outcome they show | `docs/architecture.md` (Presentation), skill `new-use-case` | ARCH-PRES-003 |
| Every CLI command goes through the edge `@async_command` (flow, end2end id, unexpected error logged with its stack, exit 1); the API's edge is `End2EndMiddleware`, installed by `create_app` | `docs/architecture.md` (Observability), skill `new-use-case` | ARCH-OBS-001; e2e `tests/e2e/test_cli_logging.py`, `tests/e2e/test_api_edge.py` |
| Logging is configured only in `src/infra/observability`; code logs with `logging.getLogger(__name__)` | `docs/architecture.md` (Observability), `CLAUDE.md` | ARCH-OBS-003 |
| Every I/O method of an adapter or transport has its span (`@traced`, or its client traced as a whole), so a flow's time per category is true | `docs/architecture.md` (Observability, I/O spans), `CLAUDE.md`, skill `new-module` | ARCH-OBS-002 |
| The Grafana dashboard is generated (`make dashboard`) and queries only the metrics, labels and attributes the application emits | `docs/architecture.md` (Observability, Dashboard), `scripts/grafana_dashboard.py` | `tests/unit/infra/observability/test_dashboard.py` (unit) |
| Only `src/infra/observability` imports the OpenTelemetry SDK, instrumentations and exporters | `docs/architecture.md` (Observability), `CLAUDE.md` | ARCH-OBS-004 |
| Output only through presenters | `docs/architecture.md` (Presentation), skill `new-use-case`, `CLAUDE.md` | ARCH-PRES-002 |
| Presentation handles `Result` / `ApplicationError` (a CLI exits 1 on failure) | `docs/architecture.md` (Errors), skill `new-use-case` | ARCH-PRES-001 |
| Shared fixtures live in a conftest, defined once | skill `how-to-test` (Where fixtures live), `tests/conftest.py` docstring | ARCH-TEST-002 |
| Unit tests use fakes, not mocks | skill `how-to-test`, skill `tdd`, `docs/architecture.md` | ARCH-TEST-001 |
| Typed code | `CLAUDE.md` | mypy strict |
| No cross-module foreign keys or SQL on another module's tables | `docs/architecture.md` (prefixes) | **gap**: no sensor yet |
| `public.py` exposes only a deliberate surface | `docs/architecture.md` | **gap**: no sensor yet |
<!-- /harness:map -->

## Lifecycle of a change

```
guides loaded ──▶ agent edits ──▶ ruff (edit) ──▶ make check + integration + revert check (turn)
   CLAUDE.md          │                                   │ fails? Claude gets [ARCH-*] Fix/Why
   skills             ▼                                   ▼
   docs          pre-commit (commit) ──▶ CI fast + integration + mutation diff (PR) ──▶ human review
                                                                           │
                              weekly: drift + mutation ◀───────────────────┘
```

## Adding or changing a control (steering)

0. Start from the ledger, `docs/steering.md`: log the incident (or bump its row) as soon as a
   trigger fires, and resolve the row with the control below, deleting it in the same PR.
1. Decide what is missing: the agent didn't know (add a **guide**), the mistake wasn't
   caught (add a **sensor**), or both. Prefer computational sensors; run them as early as
   they are cheap.
2. **Guide:** add it to `CLAUDE.md` (one line), `docs/architecture.md` or a skill, and label
   it (`> Harness · guide …` under a skill's frontmatter).
3. **Sensor:** an import-linter contract (`pyproject.toml`, with
   `broken_contract_guidance`) or a rule: first register it in `harness/rules.py` (id, rule,
   why), then write its one test in `tests/architecture/` (`test_<family>_<nnn>_...`, reporting
   `Violation(rule=Rule.<ID>, ...)` with Fix and Why) or use it from a script, then `make docs`
   (the rules table of docs/architecture.md is generated). ARCH-RULE-001 checks the registry and
   the sensors agree. Prove it with a negative test: break the rule on purpose and see it fail.
4. Add the row to this map and to the pairs table. ARCH-DOC-001 fails if a skill, hook,
   contract, ARCH rule family or sensor make target is missing here.
