import httpx

from src.infra.transports.http.adapters.httpx import HttpxTransport

PDF = b"%PDF-1.4\n\xe2\xe3\xcf\xd3\n%%EOF"  # binary: not valid UTF-8


def serving(status_code: int, content: bytes, headers: dict[str, str]) -> HttpxTransport:
    return HttpxTransport(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(status_code, content=content, headers=headers)
        )
    )


async def test_keeps_a_binary_body_byte_for_byte() -> None:
    http = serving(200, PDF, {"content-type": "application/pdf"})

    result = await http.get("https://example.test/doc")

    response = result.unwrap()
    assert response.content == PDF
    assert response.bytes == PDF
    assert response.headers["content-type"] == "application/pdf"


async def test_a_non_2xx_answer_is_a_failure_with_its_body() -> None:
    http = serving(503, b"down", {})

    result = await http.get("https://example.test/doc")

    assert result.is_failure()
    assert result.unwrap_error().status_code == 503
    assert result.unwrap_error().content == b"down"


async def test_sends_params_and_headers() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, text="{}")

    http = HttpxTransport(transport=httpx.MockTransport(handler))

    await http.get(
        "https://example.test/search",
        params={"page": "2"},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )

    [request] = seen
    assert request.url.params["page"] == "2"
    assert request.headers["x-requested-with"] == "XMLHttpRequest"
