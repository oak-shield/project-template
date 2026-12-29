import logging

import pytest

from src.modules.outbox.application.run_pending_tasks import PendingTasksRun
from src.modules.outbox.application.run_task import TaskRun
from src.modules.outbox.presentation.presenters.run import RunPresenter

RUN = PendingTasksRun(
    (
        TaskRun(1, "example.parse", "processed", None),
        TaskRun(2, "example.download", "failed", "RuntimeError: 503"),
        TaskRun(3, None, "skipped", None),
    )
)


def test_ran_prints_each_task_and_the_totals(capsys: pytest.CaptureFixture[str]) -> None:
    RunPresenter().ran(RUN)

    captured = capsys.readouterr()
    assert captured.out == (
        "example.parse #1: processed\n#3: skipped\n1 processed, 1 failed, 1 skipped\n"
    )
    assert captured.err == "example.download #2: failed: RuntimeError: 503\n"


def test_ran_logs_failures_as_warnings_and_the_totals_as_info(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO):
        RunPresenter().ran(RUN)

    assert ("WARNING", "example.download #2: failed: RuntimeError: 503") in [
        (r.levelname, r.getMessage()) for r in caplog.records
    ]
    assert ("INFO", "1 processed, 1 failed, 1 skipped") in [
        (r.levelname, r.getMessage()) for r in caplog.records
    ]


def test_nothing_to_run(capsys: pytest.CaptureFixture[str]) -> None:
    RunPresenter().ran(PendingTasksRun(()))

    assert capsys.readouterr().out == "nothing to run\n"


def test_unexpected_goes_to_stderr_and_logs_the_stack(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    RunPresenter().unexpected(RuntimeError("database is gone"))

    assert capsys.readouterr().err == "failed: database is gone\n"
    (record,) = caplog.records
    assert record.levelname == "ERROR"
    assert record.exc_info is not None
