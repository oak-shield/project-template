"""src/cli_utils.py: every CLI command is a flow, the edge where unexpected errors are logged."""

import logging
from collections.abc import Awaitable, Callable
from typing import Annotated, Any

import pytest
import typer
from opentelemetry.trace import StatusCode
from typer.testing import CliRunner

from src.cli_utils import async_command, remember_end2end_id
from src.infra.observability.flow import END2END_ATTRIBUTE, FLOW_ENTRYPOINT_ATTRIBUTE
from tests.fakes.cli import FakeContainer
from tests.fakes.otel import RecordedSpans


class BrokenContainer(FakeContainer):
    async def init_resources(self) -> None:
        raise ConnectionError("postgres is down")


def cli_with(
    body: Callable[[], Awaitable[Any]], container: FakeContainer | None = None
) -> typer.Typer:
    """A root CLI like src/main_cli.py, with one command `shop sync` of module `shop`."""

    async def sync() -> None:
        await body()

    sync.__module__ = "src.modules.shop.presentation.cli"
    shop = typer.Typer()
    shop.command()(async_command(container or FakeContainer())(sync))

    cli = typer.Typer()

    @cli.callback()
    def main(
        ctx: typer.Context,
        end2end_id: Annotated[str | None, typer.Option("--end2end-id")] = None,
    ) -> None:
        remember_end2end_id(ctx, end2end_id)

    cli.add_typer(shop, name="shop")
    return cli


async def nothing() -> None:
    return None


async def explode() -> None:
    raise RuntimeError("boom")


async def exit_one() -> None:
    raise typer.Exit(1)


def test_a_command_runs_as_the_flow_module_dot_command(spans: RecordedSpans) -> None:
    result = CliRunner().invoke(cli_with(nothing), ["shop", "sync"])

    assert result.exit_code == 0, result.output
    span = spans.named("flow shop.sync")
    assert span.attributes is not None
    assert span.attributes[FLOW_ENTRYPOINT_ATTRIBUTE] == "cli"
    assert len(str(span.attributes[END2END_ATTRIBUTE])) == 32


def test_the_end2end_id_comes_from_the_root_option(spans: RecordedSpans) -> None:
    result = CliRunner().invoke(cli_with(nothing), ["--end2end-id", "demo-123", "shop", "sync"])

    assert result.exit_code == 0, result.output
    assert spans.named("flow shop.sync").attributes[END2END_ATTRIBUTE] == "demo-123"  # type: ignore[index]


def test_an_unexpected_error_is_logged_once_with_its_stack_and_exits_1(
    spans: RecordedSpans, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.ERROR, logger="src")

    result = CliRunner().invoke(cli_with(explode), ["shop", "sync"])

    assert result.exit_code == 1
    [record] = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert record.exc_info is not None
    assert str(record.exc_info[1]) == "boom"
    assert spans.named("flow shop.sync").status.status_code is StatusCode.ERROR


def test_an_exit_code_ends_the_flow_as_an_error_without_a_stack(
    spans: RecordedSpans, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.ERROR, logger="src")

    result = CliRunner().invoke(cli_with(exit_one), ["shop", "sync"])

    assert result.exit_code == 1
    assert [r for r in caplog.records if r.levelno >= logging.ERROR] == []
    assert spans.named("flow shop.sync").status.status_code is StatusCode.ERROR


def test_a_container_that_fails_to_start_is_logged_with_its_stack_and_exits_1(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.ERROR, logger="src")

    result = CliRunner().invoke(cli_with(nothing, BrokenContainer()), ["shop", "sync"])

    assert result.exit_code == 1
    [record] = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert record.exc_info is not None
    assert str(record.exc_info[1]) == "postgres is down"
