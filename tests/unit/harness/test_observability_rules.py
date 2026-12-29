"""ARCH-OBS-001/003 checks on source snippets: what they flag, and the near misses they don't."""

from tests.architecture.test_observability import (
    commands_without_edge,
    logging_setup_calls,
    sdk_imports,
    untraced_io_methods,
)

CLI_WITH_EDGE = """
def shop_cli(container):
    app = typer.Typer()

    @app.command()
    @async_command(container)
    async def sync() -> None: ...

    @app.command(name="load")
    @async_command(container)
    async def load() -> None: ...
    return app
"""

CLI_WITHOUT_EDGE = """
def shop_cli(container):
    app = typer.Typer()

    @app.command()
    def sync() -> None:
        asyncio.run(run())

    @app.callback()
    def main() -> None: ...
    return app
"""


def test_a_command_with_the_edge_passes() -> None:
    assert commands_without_edge(CLI_WITH_EDGE) == []


def test_a_command_without_the_edge_is_flagged_but_a_callback_is_not() -> None:
    assert commands_without_edge(CLI_WITHOUT_EDGE) == ["sync"]


def test_logging_setup_outside_observability_is_flagged() -> None:
    source = """
import logging
logging.basicConfig(level="INFO")
handler = logging.StreamHandler()
logging.getLogger("src").addHandler(handler)
formatter = logging.Formatter("%(message)s")
logger = logging.getLogger("my.module")
"""

    assert sorted(logging_setup_calls(source)) == sorted(
        [
            "logging.basicConfig()",
            "logging.StreamHandler()",
            'logging.getLogger("src")',
            ".addHandler()",
            "logging.Formatter()",
            'logging.getLogger("my.module")',
        ]
    )


def test_a_module_logger_and_log_calls_pass() -> None:
    source = """
import logging
logger = logging.getLogger(__name__)
logger.info("saved %s", path)
logger.exception("failed")
logging.getLogger(__name__).warning("x")
"""

    assert logging_setup_calls(source) == []


ADAPTERS = """
class Storage:
    @traced(Category.STORAGE)
    async def upload(self) -> None: ...

    async def download(self) -> bytes: ...

    async def _retry(self) -> None: ...

    async def aclose(self) -> None: ...


class InstrumentedClient:
    def __init__(self) -> None:
        self._client = httpx.AsyncClient()
        trace_http_client(self._client)

    async def get(self) -> None: ...


class Queue:
    async def __call__(self, task: object) -> None: ...
"""


def test_an_untraced_public_io_method_is_flagged_and_the_near_misses_are_not() -> None:
    assert untraced_io_methods(ADAPTERS) == ["Storage.download", "Queue.__call__"]


def test_the_sdk_is_flagged_and_the_api_is_not() -> None:
    source = """
from opentelemetry import trace
from opentelemetry.trace import SpanKind
import opentelemetry.baggage
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
import opentelemetry.exporter.otlp.proto.http
"""

    assert sdk_imports(source) == [
        "opentelemetry.sdk.trace",
        "opentelemetry.instrumentation.httpx",
        "opentelemetry.exporter.otlp.proto.http",
    ]
