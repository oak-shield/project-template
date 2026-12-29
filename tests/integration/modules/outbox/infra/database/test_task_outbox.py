"""TaskOutboxRepository against Postgres: an enqueued task stores the flow that enqueued it."""

from opentelemetry import trace
from sqlalchemy.ext.asyncio import AsyncSession

from src.infra.observability.flow import current_end2end_id, start_flow
from src.infra.observability.propagation import continue_context
from src.modules.outbox.application.decorator import task
from src.modules.outbox.infra.database.models.task_outbox import TaskOutboxModel
from src.modules.outbox.infra.database.repositories.task_outbox import TaskOutboxRepository
from tests.fakes.otel import RecordedSpans


@task
async def traced_example_task() -> None:
    """Sample task: only enqueued."""


async def _dispatch(_: TaskOutboxModel) -> None:
    return None


async def _stored(session: AsyncSession, model: TaskOutboxModel) -> TaskOutboxModel:
    await session.flush()
    await session.refresh(model)
    return model


async def test_a_task_carries_the_flow_that_enqueued_it(
    session: AsyncSession, spans: RecordedSpans
) -> None:
    outbox = TaskOutboxRepository(session, dispatcher=_dispatch)

    with start_flow("example.create_note", "cli", end2end_id="demo-123"):
        trace_id = trace.get_current_span().get_span_context().trace_id
        model = await outbox.enqueue(traced_example_task)

    stored = await _stored(session, model)
    assert set(stored.trace_context) == {"traceparent", "baggage"}
    with continue_context(stored.trace_context):
        assert current_end2end_id() == "demo-123"
        assert trace.get_current_span().get_span_context().trace_id == trace_id


async def test_a_task_enqueued_outside_a_flow_has_nothing_to_continue(
    session: AsyncSession,
) -> None:
    outbox = TaskOutboxRepository(session, dispatcher=_dispatch)

    stored = await _stored(session, await outbox.enqueue(traced_example_task))

    assert stored.trace_context == {}
