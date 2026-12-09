from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


async def provide_async_engine(
    database_url: str,
    pool_size: int,
    max_overflow: int,
    pool_timeout: int,
    pool_recycle: int,
):
    engine = create_async_engine(
        database_url,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout,
        pool_recycle=pool_recycle,
        echo=True,
    )
    try:
        yield engine
    finally:
        await engine.dispose()


def create_session_factory(engine):
    return async_sessionmaker(bind=engine, expire_on_commit=False, class_=AsyncSession)
