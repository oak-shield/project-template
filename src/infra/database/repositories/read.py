from abc import ABC
from typing import Any, Generic

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm.strategy_options import _AbstractLoad

from src.infra.database.data_type.model_type import ModelType
from src.infra.database.data_type.pagination import Page
from src.infra.database.decorators import repository_error_handler


class BaseReadRepository(ABC, Generic[ModelType]):
    def __init__(
        self,
        model_type: type[ModelType],
        session_factory: async_sessionmaker[AsyncSession],
    ):
        self._model_type = model_type
        self._session_factory = session_factory

    @repository_error_handler
    async def get_by_id(
        self,
        id: Any,
        *options: _AbstractLoad,
    ) -> ModelType | None:
        async with self._session_factory() as session:
            if not options:
                return await session.get(self._model_type, id)
            stmt = select(self._model_type).filter_by(id=id).options(*options)
            result = await session.execute(stmt)
            return result.unique().scalar_one_or_none()

    @repository_error_handler
    async def list(self, *options: _AbstractLoad) -> list[ModelType]:
        async with self._session_factory() as session:
            stmt = select(self._model_type).options(*options)
            result = await session.execute(stmt)
            return list(result.unique().scalars().all())

    @repository_error_handler
    async def list_paginated(
        self,
        limit: int,
        offset: int = 0,
        *options: _AbstractLoad,
    ) -> Page[ModelType]:
        async with self._session_factory() as session:
            count_stmt = select(func.count()).select_from(self._model_type)
            total = (await session.execute(count_stmt)).scalar_one()

            stmt = select(self._model_type).options(*options).limit(limit).offset(offset)
            result = await session.execute(stmt)
            items = list(result.unique().scalars().all())
            return Page(items=items, total=total, limit=limit, offset=offset)
