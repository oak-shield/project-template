from collections.abc import AsyncIterator
from typing import Any

import httpx

from src.infra.observability.http import trace_http_client
from src.infra.transports.exceptions import (
    TransportError,
)
from src.infra.transports.http.ports.protocol import HttpTransportProtocol
from src.infra.transports.http.ports.response import TransportResponse
from src.types.result import Failure, Result, Success


class HttpxTransport(HttpTransportProtocol):
    def __init__(
        self,
        timeout: float | int = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(timeout=timeout, transport=transport)
        trace_http_client(self._client)

    async def get(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Result[TransportResponse, TransportResponse]:
        try:
            response = await self._client.get(url, params=params, headers=headers)
        except (httpx.RequestError, httpx.TimeoutException) as exc:
            raise TransportError(str(exc)) from exc

        transport_response = TransportResponse(
            status_code=response.status_code,
            headers=dict(response.headers),
            text=response.text,
            content=response.content,
        )

        if response.is_success:
            return Success(transport_response)
        return Failure(transport_response)

    async def aclose(self) -> None:
        await self._client.aclose()


async def provide_httpx_transport(timeout: float = 10.0) -> AsyncIterator[HttpxTransport]:
    transport = HttpxTransport(timeout=timeout)
    try:
        yield transport
    finally:
        await transport.aclose()
