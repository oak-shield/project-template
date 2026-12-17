from pathlib import Path
from typing import Any

from vcr.serializers import yamlserializer

from src.infra.transports.http.ports.protocol import HttpTransportProtocol
from src.infra.transports.http.ports.response import TransportResponse
from src.types.result import Failure, Result, Success

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


class FakeHttpTransport(HttpTransportProtocol):
    """Returns a canned response and records requested URLs."""

    def __init__(self, text: str = "", status_code: int = 200, fail: bool = False) -> None:
        self.response = TransportResponse(status_code=status_code, headers={}, text=text)
        self.fail = fail
        self.requested: list[str] = []

    @classmethod
    def from_fixture(cls, relative_path: str) -> "FakeHttpTransport":
        """A 200 whose body is an approved fixture file (tests/fixtures/<m>/...)."""
        return cls(text=(FIXTURES / relative_path).read_text())

    @classmethod
    def from_cassette(cls, relative_path: str, uri_endswith: str) -> "FakeHttpTransport":
        """Replay the one recorded interaction (vcrpy cassette) whose URI ends with `uri_endswith`.

        A non-2xx recorded status makes `get` return a Failure, like the real adapter. The same
        cassette replays the real CLI process in e2e (`run_cli(..., cassette=...)`).
        """
        cassette = yamlserializer.deserialize((FIXTURES / relative_path).read_text())
        [interaction] = [
            i for i in cassette["interactions"] if i["request"]["uri"].endswith(uri_endswith)
        ]
        response = interaction["response"]
        body = response["body"]["string"]
        status = response["status"]["code"]
        return cls(
            text=body.decode() if isinstance(body, bytes) else body,
            status_code=status,
            fail=not 200 <= status < 300,
        )

    async def get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Result[TransportResponse, TransportResponse]:
        self.requested.append(url)
        return Failure(self.response) if self.fail else Success(self.response)
