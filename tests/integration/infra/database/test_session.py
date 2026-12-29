from collections.abc import AsyncGenerator

from opentelemetry.trace import SpanKind
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from src.config.settings import Settings
from src.infra.database.session import provide_async_engine
from src.infra.observability.breakdown import category_of
from src.infra.observability.tracing import Category
from tests.fakes.otel import RecordedSpans


def _engine(settings: Settings, echo: bool = False) -> AsyncGenerator[AsyncEngine]:
    return provide_async_engine(
        settings.DATABASE_URL,
        pool_size=1,
        max_overflow=0,
        pool_timeout=5,
        pool_recycle=60,
        echo=echo,
    )


async def test_every_statement_is_a_db_span(settings: Settings, spans: RecordedSpans) -> None:
    resource = _engine(settings)
    engine = await anext(resource)
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    finally:
        await resource.aclose()

    [statement] = [s for s in spans.finished() if s.kind is SpanKind.CLIENT]
    assert category_of(statement) is Category.DB


async def test_sql_is_not_echoed_unless_asked(settings: Settings) -> None:
    quiet = _engine(settings)
    loud = _engine(settings, echo=True)
    try:
        assert (await anext(quiet)).echo is False
        assert (await anext(loud)).echo is True
    finally:
        await quiet.aclose()
        await loud.aclose()
