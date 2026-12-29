"""`outbox run`: drain once (exit 1 when a task failed) or keep draining with --watch."""

from typing import Any

import typer
from typer.testing import CliRunner

from src.modules.outbox.application.run_pending_tasks import PendingTasksRun
from src.modules.outbox.application.run_task import TaskRun
from src.modules.outbox.presentation.cli import outbox_cli
from src.types.errors import ApplicationError
from src.types.result import Result, Success
from tests.fakes.cli import FakeContainer, FakeUseCase, plain

OK = Success(PendingTasksRun((TaskRun(1, "example.parse", "processed", None),)))
KO = Success(PendingTasksRun((TaskRun(2, "example.download", "failed", "RuntimeError: 503"),)))
EMPTY = Success(PendingTasksRun(()))


def invoke(use_case: FakeUseCase, *args: str):
    cli = typer.Typer()
    cli.add_typer(outbox_cli(FakeContainer(outbox={"run_pending_tasks": use_case})), name="outbox")
    return CliRunner().invoke(cli, ["outbox", "run", *args])


def test_drains_once_and_prints_the_outcome() -> None:
    use_case = FakeUseCase(result=OK)

    result = invoke(use_case)

    assert result.exit_code == 0, result.output
    assert use_case.calls == [{"limit": None}]
    assert "example.parse #1: processed" in result.output


def test_limit_is_passed_on() -> None:
    use_case = FakeUseCase(result=EMPTY)

    invoke(use_case, "--limit", "3")

    assert use_case.calls == [{"limit": 3}]


def test_a_failed_task_exits_1() -> None:
    result = invoke(FakeUseCase(result=KO))

    assert result.exit_code == 1
    assert "example.download #2: failed: RuntimeError: 503" in plain(result.output)


def test_an_unexpected_error_exits_1() -> None:
    result = invoke(FakeUseCase(error=ApplicationError("database is gone")))

    assert result.exit_code == 1
    assert "failed: database is gone" in plain(result.output)


class Stop(Exception):
    """Ends the --watch loop in a test: an error that is not an ApplicationError escapes it."""


def cycles(*outcomes: Result[Any, Any] | Exception):
    remaining = list(outcomes)

    def respond(**_: Any) -> Result[Any, Any] | Exception:
        if not remaining:
            raise Stop
        return remaining.pop(0)

    return respond


def test_watch_keeps_draining_through_failures_and_errors() -> None:
    use_case = FakeUseCase(respond=cycles(KO, ApplicationError("database is gone"), OK))

    result = invoke(use_case, "--watch", "--interval", "0")

    assert len(use_case.calls) == 4  # three cycles, then Stop on the fourth
    output = plain(result.output)
    assert "example.download #2: failed" in output
    assert "failed: database is gone" in output
    assert "example.parse #1: processed" in output
