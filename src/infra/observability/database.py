"""SQL spans: one CLIENT span per statement, with `db.*` attributes (the `db` category)."""

from opentelemetry import metrics, trace
from opentelemetry.instrumentation.sqlalchemy.engine import EngineTracer
from opentelemetry.semconv._incubating.metrics.db_metrics import (
    create_db_client_connection_count,
)
from sqlalchemy.ext.asyncio import AsyncEngine


def trace_engine(engine: AsyncEngine) -> None:
    """Trace this engine's statements.

    Per engine, not `SQLAlchemyInstrumentor().instrument()`: that one patches `create_engine`
    for the whole process and instruments only once, and the app has two engines (write, read).
    """
    meter = metrics.get_meter("src.infra.observability.database")
    EngineTracer(  # type: ignore[no-untyped-call]  # the instrumentation ships untyped
        trace.get_tracer("src.infra.observability.database"),
        engine.sync_engine,
        create_db_client_connection_count(meter),
    )
