"""The HTTP edge: every request is one flow, under the end2end id of its `X-End2End-Id` header.

The id goes back in the response header. An unexpected error is logged with its stack (by the
flow) and answered here as a 500 that carries the id, so a caller can quote it. Errors the app
answers itself (an HTTPException) are responses, not errors to log.
"""

from typing import Any

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.infra.observability.flow import END2END_HEADER, FLOW_NAME_ATTRIBUTE, start_flow


def _route_name(scope: Scope) -> str:
    """`GET /notes/{note_id}`: the route's template, never the raw path (one name per route)."""
    route: Any = scope.get("route")
    template = getattr(route, "path", None) or "(unmatched)"
    return f"{scope['method']} {template}"


class End2EndMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        given = Headers(scope=scope).get(END2END_HEADER) or None
        end2end_id = ""
        status: int | None = None

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = int(message["status"])
                MutableHeaders(scope=message).append(END2END_HEADER, end2end_id)
            await send(message)

        try:
            with start_flow(f"{scope['method']} (unmatched)", "http", given) as end2end_id:
                try:
                    await self.app(scope, receive, send_with_id)
                finally:
                    span = trace.get_current_span()
                    name = _route_name(scope)
                    span.update_name(f"flow {name}")
                    span.set_attribute(FLOW_NAME_ATTRIBUTE, name)
                    if status is not None and status >= 500:
                        span.set_status(Status(StatusCode.ERROR, f"HTTP {status}"))
        except Exception:
            if status is not None:
                raise  # the response has started: nothing left to answer
            response = JSONResponse(
                {"detail": "Internal Server Error", "end2end_id": end2end_id},
                status_code=500,
                headers={END2END_HEADER: end2end_id},
            )
            await response(scope, receive, send)
