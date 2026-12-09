---
name: new-use-case
description: Add a use case to a module (class with perform() returning Result, @error_handler, container provider, unit test with fakes). Use when adding any new business operation.
---

> Harness · **guide** (feedforward, inferential). Checked by: ARCH-UC-001..005. Map: `docs/harness.md`.

# New use case

Satisfies UC-001..UC-005 at once. Reference: `src/modules/example/application/create_note.py`
and `tests/unit/modules/example/application/test_create_note.py`.

## 1. Class: `src/modules/<m>/application/<verb_noun>.py`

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
        ...
        if <expected failure>:
            return Failure("<message>")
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

## 3. Unit test: `tests/unit/modules/<m>/application/test_<verb_noun>.py` (UC-004)

Use the doubles in `tests/fakes/`: `FakeUnitOfWork`, `FakeHttpTransport`, `FakeBlobStorage`.
Cover at least:
- the success path, asserting **effects** (what was persisted or uploaded, and where), not only `is_success()`;
- each expected failure (returns `Failure`, writes nothing);
- an unexpected exception (raises `ApplicationError`, and `uow.rolled_back` is set).

Write the test first and watch it fail for the right reason.

## 4. Expose it (optional)

Add a CLI command in `presentation/` that calls `await container.<m>.<verb_noun>()`, then `.perform()`.

## 5. `make check`
