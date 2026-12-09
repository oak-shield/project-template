from typing import Generic

from sqlalchemy import func, select
from sqlalchemy.orm.strategy_options import _AbstractLoad

from src.infra.database.data_type.model_type import ModelType
from src.infra.database.data_type.pagination import Page
from src.infra.database.decorators import repository_error_handler
from src.infra.database.repositories.mixin.protocol import ReadRepositoryProtocol


class ReadSoftDeleteMixin(Generic[ModelType]):
    @repository_error_handler
    async def list_active(
        self: ReadRepositoryProtocol[ModelType],
        *options: _AbstractLoad,
    ) -> list[ModelType]:
        async with self._session_factory() as session:
            stmt = (
                select(self._model_type)
                .where(self._model_type.deleted_at.is_(None))
                .options(*options)
            )
            result = await session.execute(stmt)
            return list(result.unique().scalars().all())

    @repository_error_handler
    async def list_active_paginated(
        self: ReadRepositoryProtocol[ModelType],
        limit: int,
        offset: int = 0,
        *options: _AbstractLoad,
    ) -> Page[ModelType]:
        async with self._session_factory() as session:
            count_stmt = (
                select(func.count())
                .select_from(self._model_type)
                .where(self._model_type.deleted_at.is_(None))
            )
            total = (await session.execute(count_stmt)).scalar_one()

            stmt = (
                select(self._model_type)
                .where(self._model_type.deleted_at.is_(None))
                .options(*options)
                .limit(limit)
                .offset(offset)
            )
            result = await session.execute(stmt)
            items = list(result.unique().scalars().all())
            return Page(items=items, total=total, limit=limit, offset=offset)
