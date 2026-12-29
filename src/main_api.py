from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import cache

from fastapi import FastAPI

from src.appcontainer import AppContainer
from src.config.settings import create_settings
from src.infra.observability.asgi import End2EndMiddleware
from src.infra.observability.logging import configure_logging
from src.modules.example.presentation.api import example_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    container: AppContainer = app.state.container
    init = container.init_resources()
    if init is not None:
        await init
    try:
        yield
    finally:
        shutdown = container.shutdown_resources()
        if shutdown is not None:
            await shutdown


def create_app(env_file: str = ".env", container: AppContainer | None = None) -> FastAPI:
    if container is None:
        settings = create_settings(env_file)
        configure_logging(settings.LOG_LEVEL, settings.LOG_FORMAT)
        container = AppContainer()
        container.config.override(settings)

    app = FastAPI(lifespan=lifespan)
    app.state.container = container
    # The HTTP edge: each request is a flow under its X-End2End-Id (src/infra/observability).
    app.add_middleware(End2EndMiddleware)

    app.include_router(example_router(container), prefix="/example")

    return app


@cache
def _default_app() -> FastAPI:
    return create_app()


def __getattr__(name: str) -> FastAPI:
    # `src.main_api:app` (fastapi run / uvicorn) is resolved lazily (PEP 562), so importing
    # this module never reads configuration. See ARCH-CFG-002.
    if name == "app":
        return _default_app()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
