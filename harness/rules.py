"""Harness · the registry of computational rules: the ONE place a rule ID, its rule and its why
are written. Sensors refer to `Rule.<ID>` (never a plaintext id), `make docs` generates the
rules table of docs/architecture.md from it, and ARCH-RULE-001 checks that every rule is
asserted by exactly one sensor. Inferential rules (INF-*) live in docs/review-rules.md.
"""

from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True)
class RuleSpec:
    id: str  # "UC-003"; shown as [ARCH-UC-003] / [TDD-001] in sensor messages
    rule: str
    why: str
    sensor: str  # "arch": a test in tests/architecture; "script": scripts/*.py


class Rule(Enum):
    MOD_001 = RuleSpec(
        "MOD-001",
        "Each module has `container.py`, `application/` and `infra/`",
        "Same shape everywhere: predictable for people and agents",
        "arch",
    )
    MOD_002 = RuleSpec(
        "MOD-002",
        "Each module container is registered in `AppContainer`",
        "Otherwise its use cases are unreachable",
        "arch",
    )
    MOD_003 = RuleSpec(
        "MOD-003",
        "Each module is listed in the `module-layers` contract",
        "Layer rules only cover the listed modules",
        "arch",
    )
    MODEL_001 = RuleSpec(
        "MODEL-001",
        "A model inherits its module base (`ExampleModel`, ...)",
        "Gives the table prefix and module ownership",
        "arch",
    )
    MODEL_002 = RuleSpec(
        "MODEL-002",
        "A model is exported in `models/__init__.py`, and its table name starts with the module prefix",
        "`alembic/env.py` imports only the package; an unexported model gets no migrations",
        "arch",
    )
    MODEL_003 = RuleSpec(
        "MODEL-003",
        "Table prefixes are unique across modules",
        "Prevents table collisions",
        "arch",
    )
    REPO_001 = RuleSpec(
        "REPO-001",
        "Public async repository methods use `@repository_error_handler`",
        "No raw `SQLAlchemyError` leaks out",
        "arch",
    )
    REPO_002 = RuleSpec(
        "REPO-002",
        "Write repositories are in their module's `repository_map` (or in `repositories`, if shared)",
        "Otherwise `get_repository` fails at runtime",
        "arch",
    )
    REPO_003 = RuleSpec(
        "REPO-003",
        "Write repositories take `AsyncSession`; read repositories take `async_sessionmaker` and are never registered in a UoW; `*Write`/`*ReadRepository` names match their base class",
        "Writes are transactional; reads go to the replica",
        "arch",
    )
    REPO_004 = RuleSpec(
        "REPO-004",
        "A soft-delete mixin requires a model with `SoftDeleteMixin`",
        "The mixin queries `deleted_at`",
        "arch",
    )
    UC_001 = RuleSpec(
        "UC-001",
        "`perform()` has `@error_handler`",
        "One error type reaches presentation",
        "arch",
    )
    UC_002 = RuleSpec(
        "UC-002",
        "`perform()` is annotated `-> Result[...]`",
        "Expected failures are values",
        "arch",
    )
    UC_003 = RuleSpec(
        "UC-003",
        "`application/` never calls `*Repository(`, `*Transport(`, `*Adapter(`, `*Parser(`, `*Dispatcher(` or `UnitOfWork(`",
        "Keeps use cases testable and inside the UoW",
        "arch",
    )
    UC_004 = RuleSpec(
        "UC-004",
        "Each use case has `tests/unit/modules/<m>/application/test_<use case package>.py`",
        "Types can't verify behaviour",
        "arch",
    )
    UC_005 = RuleSpec(
        "UC-005",
        "Each use case is a provider in its module container",
        "Otherwise it is unreachable code",
        "arch",
    )
    UC_006 = RuleSpec(
        "UC-006",
        "`use_case.py` defines only its use case class; the models it returns go to `response.py` in the same package",
        "The use case and its contract with presentation sit side by side, each in its own file",
        "arch",
    )
    UC_007 = RuleSpec(
        "UC-007",
        "A use case lives in `application/<name>/use_case.py`, one per package, re-exported by `<name>/__init__.py`; there is no `application/responses/`",
        "The package names the use case and holds its response: no hunting for which response belongs to which use case",
        "arch",
    )
    TRANSPORT_001 = RuleSpec(
        "TRANSPORT-001",
        "A module's HTTP transport is a package `infra/transports/http/<provider>/`: `transport.py` defines only the transport class, request building goes to `request.py`, what it returns to `response.py`, all re-exported by `__init__.py`; no loose files in `transports/http/`",
        "Each provider's contract (what we send, what we get back) is found by name, apart from the code that calls it",
        "arch",
    )
    STEER_001 = RuleSpec(
        "STEER-001",
        "`docs/steering.md` holds at most 10 open incidents, each a well-formed row (kebab key once, ISO dates, `Seen` >= 1, `Caught by` in ci/human/review/agent, a proposed control)",
        "The ledger is a queue to triage, not a history: a cap forces resolving or dismissing before it grows",
        "arch",
    )
    CFG_001 = RuleSpec(
        "CFG-001",
        '`Settings` fields match `.env.example` (optional ones as `# KEY="default"`)',
        "`.env.example` is the configuration documentation",
        "arch",
    )
    CFG_002 = RuleSpec(
        "CFG-002",
        "Importing any `src` module never reads configuration (no app or Settings built at import time; `src.main_api:app` is lazy)",
        "Tests, CI and tools import modules without a `.env`",
        "arch",
    )
    DOC_002 = RuleSpec(
        "DOC-002",
        "Every use case has `docs/use-cases/<m>/<use case package>.md` with a mermaid `sequenceDiagram`, and no diagram outlives its use case",
        "A reader sees the flow and its failure paths without reading the code",
        "arch",
    )
    DOC_003 = RuleSpec(
        "DOC-003",
        "`docs/modules/<m>/er.md` and the README index match `make docs` (generated from models and use cases)",
        "A stale generated doc is a lie nobody notices",
        "arch",
    )
    DOC_005 = RuleSpec(
        "DOC-005",
        "Every `tests/**/conftest.py` is in the conftest table of skill `how-to-test`, and every package of `src/infra/` is named in `docs/architecture.md`",
        "A fixture or a shared capability nobody can find gets rebuilt; the guide has to grow with what it describes",
        "arch",
    )
    DOC_001 = RuleSpec(
        "DOC-001",
        "Every skill, hook, import contract, ARCH rule family and sensor make target appears in `docs/harness.md`",
        "An undocumented control is invisible to whoever steers the harness",
        "arch",
    )
    TASK_001 = RuleSpec(
        "TASK-001",
        "`@task` functions live in `application/`",
        "Tasks are use-case entry points",
        "arch",
    )
    TASK_002 = RuleSpec(
        "TASK-002",
        "`task_name` resolves back to the function (declared at module level)",
        "The worker imports tasks by name",
        "arch",
    )
    TASK_003 = RuleSpec(
        "TASK-003",
        'A task\'s `Provide["<module>.<provider>"]` resolves in `AppContainer`, and its tasks package is in `AppContainer.wiring_config.packages`',
        "A wrong path or a missing wiring only fails in production, inside the outbox worker",
        "arch",
    )
    TASK_004 = RuleSpec(
        "TASK-004",
        "In `application/`, `.enqueue(...)` is called inside `async with <uow>`",
        "The data and its task commit together or not at all (transactional outbox)",
        "arch",
    )
    TASK_005 = RuleSpec(
        "TASK-005",
        "One task per file: `application/tasks/<task name>.py`, defining exactly that task",
        "A task is found by its name; its file holds only what it needs",
        "arch",
    )
    TASK_006 = RuleSpec(
        "TASK-006",
        "A task's parameters (besides the ones injected with `Provide`) are annotated with JSON types: `str`, `int`, `float`, `bool`, `None`, `list[...]`, `dict[str, ...]`, or unions of them",
        "The payload is stored as JSON and passed back as `fn(**payload)`: a `UUID`, `date` or enum arrives as a string, and the task breaks only when the worker runs it",
        "arch",
    )
    RES_001 = RuleSpec(
        "RES-001",
        "Outside `src/types/`, no `isinstance(x, Success | Failure)`: use `is_success()` / `is_failure()` and `unwrap()` / `unwrap_error()`",
        "One way to consume a `Result`; isinstance couples call sites to the concrete classes",
        "arch",
    )
    MOD_004 = RuleSpec(
        "MOD-004",
        "Each module declares `ROLE` (`partner`, `application`, `platform`) in its `__init__.py`",
        "The ELT rules apply by role",
        "arch",
    )
    ELT_001 = RuleSpec(
        "ELT-001",
        "In a partner module every model is an `IngestionRecord` or a `RawRecord`, and raw data has a foreign key to an ingestion of the same module",
        "A partner only extracts and loads; provenance of every raw row",
        "arch",
    )
    ELT_002 = RuleSpec(
        "ELT-002",
        "Raw data repositories inherit `AppendOnlyWriteRepository` (no update/delete)",
        "Raw data is the record of what the partner said and when",
        "arch",
    )
    PRES_001 = RuleSpec(
        "PRES-001",
        "Presentation never discards the `Result` of `await ....perform()`",
        "A failure that only lives in a discarded value is silent: the command exits 0",
        "arch",
    )
    PRES_002 = RuleSpec(
        "PRES-002",
        "`typer.echo` / `print` only in `presentation/presenters/`",
        "Commands orchestrate; presenters own what each channel shows",
        "arch",
    )
    PRES_003 = RuleSpec(
        "PRES-003",
        "A presenter method that shows output also logs it (`logger.info/warning/error`)",
        "Echo is for people; the log is the record that is kept. An outcome only echoed is lost",
        "arch",
    )
    OBS_001 = RuleSpec(
        "OBS-001",
        "Every Typer command in `presentation/` is decorated with `@async_command(container)`",
        "It is the CLI edge: the flow, its end2end id, and the unexpected error logged with its stack and turned into exit 1",
        "arch",
    )
    OBS_002 = RuleSpec(
        "OBS-002",
        "Every public async method of an adapter (`src/infra/transports/**/adapters/`) or a module transport (`src/modules/*/infra/transport(s)/`) is `@traced(Category.<X>)`, unless its class hands its client to a `trace_*` function (`trace_http_client`); `aclose`/`close` are exempt",
        "I/O without its span is counted as code: the flow's time per category lies",
        "arch",
    )
    OBS_003 = RuleSpec(
        "OBS-003",
        "Outside `src/infra/observability/`, nothing configures logging (`basicConfig`, handlers, formatters, `setLogRecordFactory`) and loggers are only `logging.getLogger(__name__)`",
        "One logging configuration puts the end2end and trace ids on every line; a handler or logger of its own escapes it",
        "arch",
    )
    OBS_004 = RuleSpec(
        "OBS-004",
        "Only `src/infra/observability/` imports `opentelemetry.sdk`, `opentelemetry.instrumentation` or `opentelemetry.exporter`; the rest of `src` uses the API (`opentelemetry.trace`, ...) or the helpers there",
        "One place builds and wires the SDK; elsewhere a span costs nothing without it, and swapping a backend touches one package",
        "arch",
    )
    TEST_001 = RuleSpec(
        "TEST-001",
        "Unit tests (`tests/unit/`) use the fakes in `tests/fakes/`, never `unittest.mock` / `mocker`",
        "Inside-out (classic) TDD tests behaviour through real objects; mocks pin calls between layers and break on every refactor",
        "arch",
    )
    TEST_002 = RuleSpec(
        "TEST-002",
        "A fixture (or a top-level conftest function) is defined in one file only",
        "Duplicated fixtures drift apart: a fix to one copy (cleanup, isolation) misses the others",
        "arch",
    )
    RULE_001 = RuleSpec(
        "RULE-001",
        "Every rule lives in `harness/rules.py`; each arch rule is asserted by exactly one test named after it, ids are never plaintext, script rules are used by a script",
        "One registry keeps ids, sensors and docs from drifting apart; a typo in a plaintext id fails silently",
        "arch",
    )
    TDD_001 = RuleSpec(
        "TDD-001",
        "The tests a change touches fail without its change in `src/` (the TDD red step)",
        "A test that also passes on the old code proves nothing",
        "script",
    )
    TDD_002 = RuleSpec(
        "TDD-002",
        "On a PR, a `src/` change comes with a test change, unless a commit declares `Refactor: no behaviour change`",
        "An untested behaviour change can silently regress",
        "script",
    )
    TDD_003 = RuleSpec(
        "TDD-003",
        "Each changed layer (infra, infra/database, application, presentation) is proven by its own tests, which fail without that layer's change",
        "Inside-out: a layer proven only through the layers above breaks without a test pointing at it",
        "script",
    )
    TDD_004 = RuleSpec(
        "TDD-004",
        "Each changed file of shared code or an entrypoint (`src/infra`, `src/types`, `src/config`, `src/main_*.py`, `src/cli_utils.py`) is proven by a changed test that fails with only that file back at the base; new files, pure deletions and wiring (`appcontainer.py`, `container.py`, `public.py`, `__init__.py`) are exempt",
        "TDD-001 reverts all of `src/` at once: one proven file lets an untested change in another pass with it",
        "script",
    )
    INT_001 = RuleSpec(
        "INT-001",
        "The agent's `git commit` / `git push` of code (`src/`, `tests/`, `alembic/`, `pyproject.toml`, `uv.lock`) runs only after `make test-integration` passed on that same code",
        "`make check` has no database: code committed on it alone reaches the PR untested against Postgres, the GCS emulator and the real CLI",
        "script",
    )
    MUT_001 = RuleSpec(
        "MUT-001",
        "The unit tests kill every mutant of the lines a change adds or modifies in the mutated paths (`[tool.mutmut] paths_to_mutate`); an equivalent mutant is marked `# pragma: no mutate`",
        "A test that runs a line without asserting what it does lets that line break silently",
        "script",
    )
    DOC_004 = RuleSpec(
        "DOC-004",
        "A changed use case updates its sequence diagram, unless the change declares no behaviour change",
        "A diagram that silently drifts from the code is worse than none",
        "script",
    )

    @property
    def id(self) -> str:
        return self.value.id

    @property
    def label(self) -> str:
        """How a sensor message names it: ARCH-UC-003 for tests/architecture, TDD-001 for scripts."""
        return f"ARCH-{self.value.id}" if self.value.sensor == "arch" else self.value.id

    def __str__(self) -> str:
        return self.label
