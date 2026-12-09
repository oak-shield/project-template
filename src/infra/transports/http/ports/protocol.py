from typing import Any, Protocol

from src.infra.transports.http.ports.response import TransportResponse
from src.types.result import Result


class HttpTransportProtocol(Protocol):
    async def get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Result[TransportResponse, TransportResponse]:
        pass
