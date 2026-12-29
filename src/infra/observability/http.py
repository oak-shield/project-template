"""HTTP spans: one CLIENT span per request of an httpx client (the `http` category)."""

import httpx
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor


def trace_http_client(client: httpx.AsyncClient) -> None:
    """Trace this client's requests (only this client: nothing is patched process-wide)."""
    HTTPXClientInstrumentor.instrument_client(client)
