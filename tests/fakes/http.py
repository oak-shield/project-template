from pathlib import Path
from typing import Any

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
        return cls(text=(FIXTURES / relative_path).read_text())

    async def get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Result[TransportResponse, TransportResponse]:
        self.requested.append(url)
        return Failure(self.response) if self.fail else Success(self.response)
