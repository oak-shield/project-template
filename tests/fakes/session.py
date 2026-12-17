from typing import Any


class FakeSession:
    """AsyncSession stand-in for write repositories: records added rows and flushes.

    `info` is a real dict, so `register_after_commit` callbacks can be inspected and run.
    """

    def __init__(self) -> None:
        self.added: list[Any] = []
        self.flushes = 0
        self.info: dict[str, Any] = {}

    def add(self, model: Any) -> None:
        self.added.append(model)

    async def flush(self) -> None:
        self.flushes += 1


class RecordingDispatcher:
    """Outbox dispatcher stand-in: records the models it was asked to dispatch."""

    def __init__(self) -> None:
        self.dispatched: list[Any] = []

    async def __call__(self, model: Any) -> None:
        self.dispatched.append(model)
