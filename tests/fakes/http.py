from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import httpx
from vcr.serializers import yamlserializer

from src.infra.transports.http.ports.protocol import HttpTransportProtocol
from src.infra.transports.http.ports.response import TransportResponse
from src.types.result import Failure, Result, Success

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@dataclass(frozen=True)
class SentRequest:
    """One `get` a fake received: the URL, its params and headers as the caller passed them."""

    url: str
    params: dict[str, Any] = field(default_factory=dict)
    headers: dict[str, str] = field(default_factory=dict)


def _interactions(relative_path: str) -> list[dict[str, Any]]:
    cassette = yamlserializer.deserialize((FIXTURES / relative_path).read_text())
    return list(cassette["interactions"])


def _recorded_response(interaction: dict[str, Any]) -> TransportResponse:
    """A recorded vcrpy response as the real adapter would return it (body kept as bytes)."""
    response = interaction["response"]
    body = response["body"]["string"]
    content = body if isinstance(body, bytes) else body.encode()
    headers = {
        k.lower(): v[0] if isinstance(v, list) else v for k, v in response["headers"].items()
    }
    return TransportResponse(
        status_code=response["status"]["code"],
        headers=headers,
        text=content.decode(errors="replace"),
        content=content,
    )


def _as_result(response: TransportResponse) -> Result[TransportResponse, TransportResponse]:
    ok = 200 <= response.status_code < 300
    return Success(response) if ok else Failure(response)


class FakeHttpTransport(HttpTransportProtocol):
    """Returns one canned response and records the requests."""

    def __init__(
        self,
        text: str = "",
        status_code: int = 200,
        fail: bool = False,
        content: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.response = TransportResponse(
            status_code=status_code,
            headers=headers or {},
            text=text,
            content=text.encode() if content is None else content,
        )
        self.fail = fail
        self.requested: list[str] = []
        self.sent: list[SentRequest] = []

    @classmethod
    def from_fixture(cls, relative_path: str) -> "FakeHttpTransport":
        """A 200 whose body is an approved fixture file (tests/fixtures/<m>/...)."""
        return cls(text=(FIXTURES / relative_path).read_text())

    @classmethod
    def from_cassette(cls, relative_path: str, uri_endswith: str) -> "FakeHttpTransport":
        """Replay the one recorded interaction (vcrpy cassette) whose URI ends with `uri_endswith`.

        A non-2xx recorded status makes `get` return a Failure, like the real adapter.
        """
        [interaction] = [
            i for i in _interactions(relative_path) if i["request"]["uri"].endswith(uri_endswith)
        ]
        recorded = _recorded_response(interaction)
        fake = cls(fail=not 200 <= recorded.status_code < 300)
        fake.response = recorded
        return fake

    async def get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Result[TransportResponse, TransportResponse]:
        self.requested.append(url)
        self.sent.append(
            SentRequest(url=url, params=dict(params or {}), headers=dict(headers or {}))
        )
        return Failure(self.response) if self.fail else Success(self.response)


def _request_key(uri: str) -> tuple[str, str, tuple[tuple[str, str], ...]]:
    """Like vcrpy's default matchers: scheme + host + path, and the query as a sorted multiset."""
    parts = urlsplit(uri)
    return parts.scheme + "://" + parts.netloc, parts.path, tuple(sorted(parse_qsl(parts.query)))


class CassetteHttpTransport(HttpTransportProtocol):
    """Replays a whole vcrpy cassette: each `get` is answered by the interaction recorded for
    the same URL and query (params encoded the way httpx sends them). A request that was not
    recorded fails the test, as `record_mode="none"` does in e2e.
    """

    def __init__(self, relative_path: str) -> None:
        self._responses = {
            _request_key(i["request"]["uri"]): _recorded_response(i)
            for i in _interactions(relative_path)
        }
        self.sent: list[SentRequest] = []

    async def get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Result[TransportResponse, TransportResponse]:
        self.sent.append(
            SentRequest(url=url, params=dict(params or {}), headers=dict(headers or {}))
        )
        uri = str(httpx.URL(url, params=params))
        response = self._responses.get(_request_key(uri))
        if response is None:
            raise AssertionError(f"request not in the cassette: {uri}")
        return _as_result(response)
