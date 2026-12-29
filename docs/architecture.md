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
                 src/infra   (shared: database, transports, observability; knows NO module)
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
  `await uow.get_repository(TaskOutboxRepository).enqueue(fn, payload={...})`. The payload is
  JSON and comes back as `fn(**payload)`, so a task's parameters are JSON types (TASK-006): ids
  as `str`, converted inside the task.
- A task gets its use case by injection, not by building it:
  `@task` + `@inject`, a parameter `use_case: X = Provide["<module>.<provider>"]`, and the
  tasks package listed in `AppContainer.wiring_config.packages` (TASK-003 checks both). The outbox worker then
  only calls `await fn(**payload)`. Tests pass the use case explicitly.
- A task raises on `Failure` (`ApplicationError`), so the worker records the error and attempts.
- A task keeps the flow that enqueued it: `enqueue` stores its trace and end2end id in
  `trace_context`, and the worker continues them (see Observability, Across a queue).
- A task is **idempotent** (INF-TASK-001): delivery is at least once, so running it twice has
  the effect of running it once, and "already done" is a success, not a `Failure`.
- Example: `src/modules/example/application/tasks/note_created.py` (enqueued by
  `CreateNote`; its docstring shows the injection pattern).

**Running tasks (the worker).** The table `outbox_task_outbox` is the source of truth; a queue
only delivers. `RunTask` runs one task by id: it locks the row (`FOR UPDATE SKIP LOCKED`, so two
workers never run the same task), runs the task as its own flow (`continue_context` +
`start_flow(task_name, "task")`), and stores the outcome in the same transaction:
`processed_at` on success; `error` and `attempts` on failure, the task staying pending. A failing
task is an outcome, never an error of the worker. `RunPendingTasks` drains the due tasks (`run_at`
empty or past) through `RunTask`, each at most once per drain, tasks enqueued meanwhile included.
`outbox run` drains once (exit 1 when a task failed); `outbox run --watch` keeps draining. One task
at a time per process.

After the commit the dispatcher only logs, and `outbox run` is how tasks run. Publishing to a real
queue (Cloud Tasks, Pub/Sub) is left for each project: the table stays the source of truth, and
the queue's consumer calls `RunTask` with the row id.

## Adapters behind ports

Anything that speaks an external format or system (HTTP, a bucket, a CSV export) is an
**adapter** in infra, behind a **port**: a `Protocol` in a `ports/protocol.py` next to it, e.g.
`src/infra/transports/http/ports/protocol.py` (implemented by the httpx adapter) or
`src/infra/transports/blob_storage/ports/protocol.py` (the GCS adapter). A module-specific
format (say, a partner's CSV export) follows the same shape inside the module:
`src/modules/<m>/infra/files/ports/protocol.py` with the adapter next to it. The use case
receives the port; `container.py` injects the adapter (UC-003: application never builds one). The format can then change, or be faked in a test,
without touching the use case.

A module's HTTP client of one provider is a package, `infra/transports/http/<provider>/`
(TRANSPORT-001):

```
infra/transports/http/<provider>/
  __init__.py     re-exports what callers use (<Provider>Transport, <Provider>Page, ...)
  request.py      what we send: params, paths, headers (SearchRequest, DownloadRequest)
  response.py     what comes back, parsed from the TransportResponse (<Provider>Page, ...)
  transport.py    only the transport class: it builds a request, calls the HTTP port, parses
```

The provider's contract (request and response) then reads apart from the calling code, and a
change in the provider's format lands in one named file.

## Presentation: presenters and response models

Each use case is a package, `src/modules/<m>/application/<verb_noun>/` (UC-007):

```
application/<verb_noun>/
  __init__.py     re-exports the use case and its response (callers import the package)
  use_case.py     only the use case class (UC-006)
  response.py     what it returns (optional)
```

A use case returns a **response model**: a small frozen dataclass, the use case's contract with
whoever calls it, defined next to the use case in its `response.py` (UC-006), so the pair is
found by name (`src/modules/outbox/application/run_task/`). A model already in infra (e.g.
`NoteModel`) may be returned as is, and then there is no `response.py`
(`src/modules/example/application/create_note/`). Outbox tasks are not part of a use case
package: they are entry points, like a CLI command, and live in `application/tasks/` (TASK-005).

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

## Observability

`src/infra/observability/` instruments the application with OpenTelemetry. It knows no module;
modules never touch the SDK.

- **Flow.** Each execution (a CLI command, an HTTP request, an outbox task) is one *flow*:
  `start_flow(name, entrypoint, end2end_id)` (`flow.py`) opens its root span. The **end2end id**
  is chosen by the caller (the `X-End2End-Id` header, a CLI option), or generated if absent. It
  travels as OTel baggage (`current_end2end_id()`), is an attribute of the flow span, and goes on
  every log line. It is not the trace id: it survives a queue, where a new trace starts.
- **Error edge.** An exception that escapes a flow is logged there with its stack, recorded on
  the span (status ERROR) and raised again for the entrypoint to turn into an exit code or a
  response. Expected failures stay `Result` values (see Errors).
- **Edges.** The CLI: every command is decorated with `@async_command(container)`
  (`src/cli_utils.py`, OBS-001). It runs as the flow `<module>.<command>`, under the root option
  `--end2end-id` (env `END2END_ID`); an unexpected error, also one starting the container, is
  logged once with its stack and exits 1, and a chosen `typer.Exit(1)` marks the flow as an
  error without a stack. The API: `create_app` installs `End2EndMiddleware` (`asgi.py`). Each
  request is the flow `GET /notes/{note_id}` (the route's template), under the `X-End2End-Id`
  header, which comes back in the response; an unexpected error answers 500 with the
  `end2end_id` in the body. An `HTTPException` is an answer, not an error to log.
- **Use cases.** `@error_handler` (kernel, OpenTelemetry API only) runs each `perform()` in a
  span named after it (`CreateNote.perform`), with `app.use_case.outcome`: `success`,
  `failure` (an expected `Failure`, not an error) or `error` (status ERROR). Nothing to add in a
  use case: UC-001 already requires the decorator.
- **Logs.** Code logs with `logging.getLogger(__name__)` (OBS-003). Loggers are never injected: the
  *configuration* is (`configure_logging(level, LOG_FORMAT)` in `logging.py`). A record factory
  adds `end2end_id`, `trace_id` and `span_id` to every record, so they reach every handler,
  pytest's `caplog` included. `LOG_FORMAT=text` (dev) or `json` (one object per line, prod).
- **Time per category.** `FlowBreakdownProcessor` (`breakdown.py`) splits each flow's duration
  into `db`, `http`, `storage`, `queue` and `code`. Each instant goes to the innermost I/O span
  covering it, so parallel calls count once and the parts add up to the total. It records the
  histograms `app.flow.duration` and `app.flow.time`, and logs one line per flow:
  `flow example.create_note ok 0.60s: db 0.00s http 0.30s storage 0.20s queue 0.00s code 0.10s`.
- **I/O spans.** A span of kind CLIENT with `db.*` or `http.*` attributes is I/O, and so is any
  span with `app.io.category`. Where each one comes from:
  - `db`: every SQL statement, through `trace_engine(engine)` (`database.py`), called by
    `provide_async_engine` for both engines (write and read replica). `DATABASE_ECHO` (default
    off) still prints the SQL if wanted.
  - `http`: every request of the shared httpx client, through `trace_http_client(client)`
    (`http.py`); each module transport method also has `@traced(Category.HTTP)`, so the trace
    shows `<Provider>Transport.search` around its `GET`.
  - `storage`: `@traced(Category.STORAGE)` on `GcpStorageAdapter`.
  - `queue`: `@traced(Category.QUEUE)` on the outbox `QueueDispatcher`. Enqueuing is an `INSERT`,
    so it counts as `db`.

  A new adapter or transport decorates each public async method with `@traced(Category.<X>)`
  (`tracing.py`), or hands its client to a `trace_*` helper (OBS-002). Only this package imports
  the OpenTelemetry SDK, instrumentations and exporters; the rest of `src` uses the API
  (OBS-004).
- **Across a queue.** `inject_context()` gives the trace and baggage as strings to store with a
  task; `continue_context(carrier)` resumes them (`propagation.py`). `TaskOutboxRepository.enqueue`
  stores it in `outbox_task_outbox.trace_context`, so a task carries the flow that enqueued it.
  The outbox worker runs each task inside
  `with continue_context(row.trace_context), start_flow(row.task_name, "task"):`. The task is
  then its own flow, in the same trace and under the same end2end id as the command or request
  that enqueued it.
- **Setup.** `AppContainer.observability` is a Resource (`setup.py`): it installs the providers
  on `init_resources()` and flushes them on shutdown. It exports over OTLP/HTTP only when
  `OTEL_EXPORTER_OTLP_ENDPOINT` is set (locally: `docker compose up -d otel-lgtm`, then
  `http://localhost:4318`; Grafana on `http://localhost:3000`). Flows are measured and logged
  either way.
- **Dashboard.** "Project Template · Flows" (`observability/grafana/dashboards/flows.json`),
  provisioned in the local `otel-lgtm`. It shows executions, failures and p50/p95 per flow, the
  time per category, and traces and logs filtered by end2end id. It is generated by
  `scripts/grafana_dashboard.py` (`make dashboard`); never edit the JSON by hand.
  `tests/unit/infra/observability/test_dashboard.py` checks the JSON is the generator's output
  and that every metric, label and attribute it queries is one the application emits.
  Counters are cumulative, and each CLI command is a process that exports once, when it ends:
  its series has a single sample, which `increase()` can't use. The queries take the growth
  within the window as the last value minus the one just before it, or the whole last value
  for a series born inside the window. The histograms have buckets in seconds (`SECONDS_BUCKETS`).
- **Tests.** The `spans` fixture (`tests/conftest.py`) gives the spans finished during a
  test, from the SDK's in-memory exporter (a fake, not a mock).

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
| UC-004 | Each use case has `tests/unit/modules/<m>/application/test_<use case package>.py` | Types can't verify behaviour |
| UC-005 | Each use case is a provider in its module container | Otherwise it is unreachable code |
| UC-006 | `use_case.py` defines only its use case class; the models it returns go to `response.py` in the same package | The use case and its contract with presentation sit side by side, each in its own file |
| UC-007 | A use case lives in `application/<name>/use_case.py`, one per package, re-exported by `<name>/__init__.py`; there is no `application/responses/` | The package names the use case and holds its response: no hunting for which response belongs to which use case |
| TRANSPORT-001 | A module's HTTP transport is a package `infra/transports/http/<provider>/`: `transport.py` defines only the transport class, request building goes to `request.py`, what it returns to `response.py`, all re-exported by `__init__.py`; no loose files in `transports/http/` | Each provider's contract (what we send, what we get back) is found by name, apart from the code that calls it |
| STEER-001 | `docs/steering.md` holds at most 10 open incidents, each a well-formed row (kebab key once, ISO dates, `Seen` >= 1, `Caught by` in ci/human/review/agent, a proposed control) | The ledger is a queue to triage, not a history: a cap forces resolving or dismissing before it grows |
| CFG-001 | `Settings` fields match `.env.example` (optional ones as `# KEY="default"`) | `.env.example` is the configuration documentation |
| CFG-002 | Importing any `src` module never reads configuration (no app or Settings built at import time; `src.main_api:app` is lazy) | Tests, CI and tools import modules without a `.env` |
| DOC-002 | Every use case has `docs/use-cases/<m>/<use case package>.md` with a mermaid `sequenceDiagram`, and no diagram outlives its use case | A reader sees the flow and its failure paths without reading the code |
| DOC-003 | `docs/modules/<m>/er.md` and the README index match `make docs` (generated from models and use cases) | A stale generated doc is a lie nobody notices |
| DOC-005 | Every `tests/**/conftest.py` is in the conftest table of skill `how-to-test`, and every package of `src/infra/` is named in `docs/architecture.md` | A fixture or a shared capability nobody can find gets rebuilt; the guide has to grow with what it describes |
| DOC-001 | Every skill, hook, import contract, ARCH rule family and sensor make target appears in `docs/harness.md` | An undocumented control is invisible to whoever steers the harness |
| TASK-001 | `@task` functions live in `application/` | Tasks are use-case entry points |
| TASK-002 | `task_name` resolves back to the function (declared at module level) | The worker imports tasks by name |
| TASK-003 | A task's `Provide["<module>.<provider>"]` resolves in `AppContainer`, and its tasks package is in `AppContainer.wiring_config.packages` | A wrong path or a missing wiring only fails in production, inside the outbox worker |
| TASK-004 | In `application/`, `.enqueue(...)` is called inside `async with <uow>` | The data and its task commit together or not at all (transactional outbox) |
| TASK-005 | One task per file: `application/tasks/<task name>.py`, defining exactly that task | A task is found by its name; its file holds only what it needs |
| TASK-006 | A task's parameters (besides the ones injected with `Provide`) are annotated with JSON types: `str`, `int`, `float`, `bool`, `None`, `list[...]`, `dict[str, ...]`, or unions of them | The payload is stored as JSON and passed back as `fn(**payload)`: a `UUID`, `date` or enum arrives as a string, and the task breaks only when the worker runs it |
| RES-001 | Outside `src/types/`, no `isinstance(x, Success \| Failure)`: use `is_success()` / `is_failure()` and `unwrap()` / `unwrap_error()` | One way to consume a `Result`; isinstance couples call sites to the concrete classes |
| MOD-004 | Each module declares `ROLE` (`partner`, `application`, `platform`) in its `__init__.py` | The ELT rules apply by role |
| ELT-001 | In a partner module every model is an `IngestionRecord` or a `RawRecord`, and raw data has a foreign key to an ingestion of the same module | A partner only extracts and loads; provenance of every raw row |
| ELT-002 | Raw data repositories inherit `AppendOnlyWriteRepository` (no update/delete) | Raw data is the record of what the partner said and when |
| PRES-001 | Presentation never discards the `Result` of `await ....perform()` | A failure that only lives in a discarded value is silent: the command exits 0 |
| PRES-002 | `typer.echo` / `print` only in `presentation/presenters/` | Commands orchestrate; presenters own what each channel shows |
| PRES-003 | A presenter method that shows output also logs it (`logger.info/warning/error`) | Echo is for people; the log is the record that is kept. An outcome only echoed is lost |
| OBS-001 | Every Typer command in `presentation/` is decorated with `@async_command(container)` | It is the CLI edge: the flow, its end2end id, and the unexpected error logged with its stack and turned into exit 1 |
| OBS-002 | Every public async method of an adapter (`src/infra/transports/**/adapters/`) or a module transport (`src/modules/*/infra/transport(s)/`) is `@traced(Category.<X>)`, unless its class hands its client to a `trace_*` function (`trace_http_client`); `aclose`/`close` are exempt | I/O without its span is counted as code: the flow's time per category lies |
| OBS-003 | Outside `src/infra/observability/`, nothing configures logging (`basicConfig`, handlers, formatters, `setLogRecordFactory`) and loggers are only `logging.getLogger(__name__)` | One logging configuration puts the end2end and trace ids on every line; a handler or logger of its own escapes it |
| OBS-004 | Only `src/infra/observability/` imports `opentelemetry.sdk`, `opentelemetry.instrumentation` or `opentelemetry.exporter`; the rest of `src` uses the API (`opentelemetry.trace`, ...) or the helpers there | One place builds and wires the SDK; elsewhere a span costs nothing without it, and swapping a backend touches one package |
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
On each PR, `make mutation-diff` (MUT-001) mutates only the lines the PR adds or changes in
`application/`, so the missing assertions show up while the change is fresh; it is informative
too, until its noise (equivalent mutants) is known.
