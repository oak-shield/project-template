import logging

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from opentelemetry.trace import StatusCode

from src.infra.observability.asgi import End2EndMiddleware
from src.infra.observability.flow import (
    END2END_ATTRIBUTE,
    END2END_HEADER,
    FLOW_ENTRYPOINT_ATTRIBUTE,
    FLOW_NAME_ATTRIBUTE,
    current_end2end_id,
)
from tests.fakes.otel import RecordedSpans


def build() -> FastAPI:
    app = FastAPI()
    app.add_middleware(End2EndMiddleware)

    @app.get("/notes/{note_id}")
    async def note(note_id: str) -> dict[str, str | None]:
        return {"note": note_id, "seen": current_end2end_id()}

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("database exploded")

    @app.get("/missing")
    async def missing() -> None:
        raise HTTPException(status_code=404, detail="no such note")

    return app


async def get(path: str, headers: dict[str, str] | None = None):  # type: ignore[no-untyped-def]
    async with AsyncClient(transport=ASGITransport(app=build()), base_url="http://test") as c:
        return await c.get(path, headers=headers)


async def test_a_request_is_a_flow_under_the_end2end_id_its_caller_sent(
    spans: RecordedSpans,
) -> None:
    response = await get("/notes/42", {END2END_HEADER: "demo-123"})

    assert response.status_code == 200
    assert response.json() == {"note": "42", "seen": "demo-123"}
    assert response.headers[END2END_HEADER] == "demo-123"
    span = spans.named("flow GET /notes/{note_id}")
    assert span.attributes is not None
    assert span.attributes[FLOW_NAME_ATTRIBUTE] == "GET /notes/{note_id}"
    assert span.attributes[FLOW_ENTRYPOINT_ATTRIBUTE] == "http"
    assert span.attributes[END2END_ATTRIBUTE] == "demo-123"


async def test_without_the_header_an_id_is_generated_and_returned(spans: RecordedSpans) -> None:
    response = await get("/notes/42")

    generated = response.headers[END2END_HEADER]
    assert len(generated) == 32
    assert response.json()["seen"] == generated


async def test_an_unexpected_error_is_logged_once_with_its_stack_and_answers_500_with_the_id(
    spans: RecordedSpans, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.ERROR)

    response = await get("/boom", {END2END_HEADER: "demo-500"})

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error", "end2end_id": "demo-500"}
    assert response.headers[END2END_HEADER] == "demo-500"
    [record] = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert record.exc_info is not None
    assert str(record.exc_info[1]) == "database exploded"
    assert spans.named("flow GET /boom").status.status_code is StatusCode.ERROR


async def test_an_http_error_the_app_chose_is_an_answer_not_an_error_log(
    spans: RecordedSpans, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.ERROR)

    response = await get("/missing")

    assert response.status_code == 404
    assert [r for r in caplog.records if r.levelno >= logging.ERROR] == []
    assert spans.named("flow GET /missing").status.status_code is StatusCode.UNSET


async def test_a_path_no_route_matches_is_named_without_the_raw_path(
    spans: RecordedSpans,
) -> None:
    response = await get("/nowhere/123")

    assert response.status_code == 404
    spans.named("flow GET (unmatched)")
