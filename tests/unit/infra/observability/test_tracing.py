import pytest
from opentelemetry.trace import SpanKind, StatusCode

from src.infra.observability.tracing import CATEGORY_ATTRIBUTE, Category, traced
from tests.fakes.otel import RecordedSpans


class Storage:
    @traced(Category.STORAGE)
    async def upload(self, path: str) -> str:
        return f"saved {path}"

    @traced(Category.HTTP, name="partner.search")
    async def search(self) -> None:
        raise ConnectionError("down")


async def test_a_traced_method_runs_inside_a_client_span_of_its_category(
    spans: RecordedSpans,
) -> None:
    result = await Storage().upload("a.csv")

    assert result == "saved a.csv"
    span = spans.named("Storage.upload")
    assert span.kind is SpanKind.CLIENT
    assert span.attributes is not None
    assert span.attributes[CATEGORY_ATTRIBUTE] == "storage"


async def test_a_traced_method_that_raises_marks_its_span_as_error(spans: RecordedSpans) -> None:
    with pytest.raises(ConnectionError):
        await Storage().search()

    span = spans.named("partner.search")
    assert span.status.status_code is StatusCode.ERROR
    assert span.attributes[CATEGORY_ATTRIBUTE] == "http"  # type: ignore[index]


def test_traced_marks_the_function_for_the_harness() -> None:
    assert getattr(Storage.upload, "__harness_traced__", False) is True
