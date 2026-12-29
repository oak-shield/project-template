---
name: new-use-case
description: Add a use case to a module (class with perform() returning Result, @error_handler, container provider, unit test with fakes). Use when adding any new business operation.
---

> Harness · **guide** (feedforward, inferential). Checked by: ARCH-UC-001..007, ARCH-RES-001, ARCH-TASK-006, INF-TASK-001, revert check
> TDD-001..004. Map: `docs/harness.md`.

# New use case

Built inside-out (skill `tdd`): write the signature of `perform()` as a plan, then build and
test what it needs in `infra/` first (transport with an approved fixture, model and migration,
repository), each with its own red-green. Only then the steps below, in this order: the unit
test (step 3) before the class (step 1).

Satisfies UC-001..UC-007 at once. Reference: `src/modules/example/application/create_note/`
and `tests/unit/modules/example/application/test_create_note.py`; with a response:
`src/modules/outbox/application/run_task/`.

## 0. The package: `src/modules/<m>/application/<verb_noun>/` (UC-007)

```
<verb_noun>/
  __init__.py     re-exports the use case (and its response), with __all__
  use_case.py     only the use case class (UC-006)
  response.py     what perform() returns, if it is not a model infra already has (e.g. NoteModel)
```

```python
# <verb_noun>/__init__.py
"""Use case: <one line>."""

from src.modules.<m>.application.<verb_noun>.response import <Result>
from src.modules.<m>.application.<verb_noun>.use_case import <VerbNoun>

__all__ = ["<VerbNoun>", "<Result>"]
```

```python
# <verb_noun>/response.py
from dataclasses import dataclass


@dataclass(frozen=True)
class <Result>:
    """What <VerbNoun> returns: <fields, in one line>."""

    ...
```

Everyone else imports the package (`from src.modules.<m>.application.<verb_noun> import
<VerbNoun>`). Inside `use_case.py`, import the response from `.response`'s full path
(`...<verb_noun>.response`), not from the package that is still being initialised.

## 1. Class: `src/modules/<m>/application/<verb_noun>/use_case.py`

```python
import logging

from src.infra.database.unit_of_work import UnitOfWork
from src.types.decorators import error_handler
from src.types.result import Failure, Result, Success

logger = logging.getLogger(__name__)


class <VerbNoun>:
    def __init__(self, uow: UnitOfWork, <port>: <PortProtocol>) -> None:
        self.__uow = uow            # dependencies are injected, never built here (UC-003)
        self.__<port> = <port>

    @error_handler                  # UC-001
    async def perform(self, <args>) -> Result[<Value>, str]:   # UC-002
        response = await self.__<port>.<call>(...)
        if response.is_failure():                 # never isinstance on a Result (RES-001)
            return Failure(f"<message>: {response.unwrap_error()!r}")
        data = response.unwrap()                  # typed, no narrowing needed
        async with self.__uow as uow:
            repo = uow.get_repository(<X>WriteRepository)
            ...
        return Success(<value>)
```

- Depend on ports (`HttpTransportProtocol`, `BlobStorageProtocol`, module transports), not on adapters.
- Anything that must happen only after commit (sending, enqueueing) goes through the outbox
  (`from src.modules.outbox.public import TaskOutboxRepository, task`) or `register_after_commit`.

## 2. Provider in `src/modules/<m>/container.py` (UC-005)

```python
<verb_noun> = providers.Factory(
    <VerbNoun>,
    uow=providers.Factory(uow_provider, repository_registry=repository_registry),
    <port>=<port_provider>,
)
```

## 3. Unit test: `tests/unit/modules/<m>/application/test_<verb_noun>.py` (UC-004), written first

Use the doubles in `tests/fakes/`: `FakeUnitOfWork`, `FakeHttpTransport`, `FakeBlobStorage`,
`FakeSession`. No mocks (ARCH-TEST-001).
Cover at least:
- the success path, asserting **effects** (what was persisted or uploaded, and where), not only `is_success()`;
- each expected failure (returns `Failure`, writes nothing);
- an unexpected exception (raises `ApplicationError`, and `uow.rolled_back` is set).

Write the test first and watch it fail for the right reason.

## 4. Expose it (optional), last

Start with an e2e test in `tests/e2e/modules/<m>/` (see `tests/e2e/modules/example/`), then add a CLI
command in `presentation/` that calls `await container.<m>.<verb_noun>()`, then `.perform(...)`
with keyword arguments (`FakeUseCase` records them).
The command is `@app.command()` then `@async_command(container)` (ARCH-OBS-001): that edge makes
it a flow with an end2end id and logs any unexpected error with its stack. The use case itself
needs nothing for observability: `@error_handler` already gives it a span.
Handle the `Result` (ARCH-PRES-001) and hand each outcome to a presenter in
`presentation/presenters/<command>.py` (ARCH-PRES-002: no `typer.echo` in the command itself):
`presenter.saved(...)` on `Success`; on `Failure` or `ApplicationError`, `presenter.failed(...)` /
`presenter.unexpected(...)` and `raise typer.Exit(1)`. Each presenter method also logs the
outcome (ARCH-PRES-003: info / warning / error with `exc_info`). Unit-test the presenter with
`capsys` (output) and `caplog` (level and message). Unit-test the command with
`FakeContainer` / `FakeUseCase` (`tests/fakes/cli.py`), see `tests/unit/modules/example/presentation/`.

## Deferred work (optional): an outbox task

Work that must happen after the commit (parse a saved file, notify) is an outbox task, enqueued
in the same UoW (ARCH-TASK-004): see docs/architecture.md, "Deferred work: outbox tasks", and
`src/modules/example/application/tasks/note_created.py` (one task per file, ARCH-TASK-005).
The task receives this use case by
`Provide["<m>.<verb_noun>"]` (TASK-003), and its unit test passes a `FakeUseCase` explicitly.
In the use case's unit test, register `FakeTaskOutbox` (`tests/fakes/outbox.py`) in the
`FakeUnitOfWork` and assert what was enqueued.
The task's parameters are JSON types (ARCH-TASK-006: ids as `str`, converted inside the task),
and the task is idempotent (INF-TASK-001): delivery is at least once, so "already done" returns
success instead of a `Failure`. `outbox run` executes the pending tasks locally.

## 5. Sequence diagram: `docs/use-cases/<m>/<verb_noun>.md` (DOC-002, DOC-004)

Written by hand, from the code you just wrote: participants, the order of calls, and every
failure path as an `alt` block. Reference: `docs/use-cases/example/create_note.md`.

````markdown
# `<m>.<VerbNoun>`

<One paragraph: what it does and who calls it.> Code: `src/modules/<m>/application/<verb_noun>/use_case.py`.

```mermaid
sequenceDiagram
    autonumber
    actor Caller as <CLI command or API route>
    participant UC as <VerbNoun>
    participant P as <Port / transport>
    participant UoW as UnitOfWork
    participant Repo as <X>WriteRepository

    Caller->>UC: perform(<args>)
    UC->>P: <call>
    alt <expected failure>
        P-->>UC: Failure(...)
        UC-->>Caller: Failure(<message>)
    else success
        P-->>UC: Success(...)
        UC->>UoW: begin
        UC->>Repo: <write>
        UC->>UoW: commit
        UC-->>Caller: Success(<value>)
    end
```

## Failure paths

- <each Failure and what is (not) written; what an unexpected error rolls back>
````

Keep message text plain (no `<`, `>`, `;` or quotes inside the diagram). Every later change to
the use case updates this file in the same change (DOC-004); a pure refactor declares itself
instead. Then `make docs` to index it in the README.

## 6. `make check`
