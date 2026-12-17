import re
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

from src.types.result import Result


class FakeUseCase:
    """Use case stand-in that records each call's kwargs.

    It returns `result`, raises `error`, or, per call, returns (or raises) what
    `respond(**kwargs)` gives.
    """

    def __init__(
        self,
        result: Result[Any, Any] | None = None,
        error: Exception | None = None,
        respond: Callable[..., Result[Any, Any] | Exception] | None = None,
    ) -> None:
        self.result = result
        self.error = error
        self.respond = respond
        self.calls: list[dict[str, Any]] = []

    async def perform(self, **kwargs: Any) -> Result[Any, Any]:
        self.calls.append(kwargs)
        outcome = self.respond(**kwargs) if self.respond else (self.error or self.result)
        if isinstance(outcome, Exception):
            raise outcome
        assert outcome is not None
        return outcome


class FakeContainer:
    """AppContainer stand-in for CLI tests: `container.<module>.<provider>()` returns a use case.

    `FakeContainer(example={"create_note": use_case})`. No resources, no database.
    """

    def __init__(self, **modules: dict[str, Any]) -> None:
        for module, providers in modules.items():
            setattr(
                self, module, SimpleNamespace(**{n: _provider(u) for n, u in providers.items()})
            )

    async def init_resources(self) -> None: ...

    async def shutdown_resources(self) -> None: ...


def _provider(use_case: Any) -> Any:
    async def provide() -> Any:
        return use_case

    return provide


_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_BOX = re.compile(r"[\u2500-\u257f]")


def plain(output: str) -> str:
    """CLI output without colours or Rich panel borders, whitespace collapsed.

    Rich forces colours and panels when it detects CI (GITHUB_ACTIONS), so assert on this.
    """
    return " ".join(_BOX.sub(" ", _ANSI.sub("", output)).split())
