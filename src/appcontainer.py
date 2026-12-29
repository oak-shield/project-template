from dependency_injector import containers, providers

from src.config.settings import Settings
from src.infra.database.session import create_session_factory, provide_async_engine
from src.infra.database.unit_of_work import UnitOfWork
from src.infra.observability.setup import provide_observability
from src.infra.transports.blob_storage.adapters.gcp_storage import provide_gcp_storage_adapter
from src.infra.transports.http.adapters.httpx import provide_httpx_transport
from src.modules.example.container import ExampleContainer
from src.modules.outbox.container import OutboxContainer


class AppContainer(containers.DeclarativeContainer):
    # Packages whose functions receive providers via @inject + Provide["..."] (outbox tasks,
    # one per file). ARCH-TASK-003 checks every task is wired and every Provide path resolves.
    wiring_config = containers.WiringConfiguration(
        packages=["src.modules.example.application.tasks"],
    )

    config = providers.Singleton(Settings)

    observability = providers.Resource(
        provide_observability,
        service_name=config.provided.OTEL_SERVICE_NAME,
        environment=config.provided.ENVIRONMENT,
        otlp_endpoint=config.provided.OTEL_EXPORTER_OTLP_ENDPOINT,
    )

    engine = providers.Resource(
        provide_async_engine,
        database_url=config.provided.DATABASE_URL,
        pool_size=config.provided.DATABASE_POOL_SIZE,
        max_overflow=config.provided.DATABASE_MAX_OVERFLOW,
        pool_timeout=config.provided.DATABASE_POOL_TIMEOUT,
        pool_recycle=config.provided.DATABASE_POOL_RECYCLE,
        echo=config.provided.DATABASE_ECHO,
    )
    session_factory = providers.Singleton(create_session_factory, engine=engine)

    read_engine = providers.Resource(
        provide_async_engine,
        database_url=config.provided.READ_DATABASE_URL,
        pool_size=config.provided.DATABASE_POOL_SIZE,
        max_overflow=config.provided.DATABASE_MAX_OVERFLOW,
        pool_timeout=config.provided.DATABASE_POOL_TIMEOUT,
        pool_recycle=config.provided.DATABASE_POOL_RECYCLE,
        echo=config.provided.DATABASE_ECHO,
    )
    read_session_factory = providers.Singleton(create_session_factory, engine=read_engine)

    httpx_transport = providers.Resource(provide_httpx_transport)
    blob_storage = providers.Resource(
        provide_gcp_storage_adapter,
        api_endpoint=config.provided.STORAGE_EMULATOR_HOST,
    )

    uow = providers.Factory(
        UnitOfWork,
        session_factory=session_factory,
    )

    outbox = providers.Container(
        OutboxContainer,
        uow_provider=uow,
        queue_url=config.provided.QUEUE_URL,
    )

    example = providers.Container(
        ExampleContainer,
        uow_provider=uow,
        read_session_factory=read_session_factory,
        shared_repositories=outbox.repositories,
    )
