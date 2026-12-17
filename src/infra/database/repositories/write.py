from abc import ABC
from typing import Any, Generic

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.strategy_options import _AbstractLoad

from src.infra.database.data_type.model_type import ModelType
from src.infra.database.decorators import repository_error_handler


class AppendOnlyWriteRepository(ABC, Generic[ModelType]):
    """Writes that only add rows: create, add_all (plus reads). No update, no delete.

    For raw data of partner modules (RawRecord, ARCH-ELT-002); BaseWriteRepository builds on it.
    """

    def __init__(self, model_type: type[ModelType], session: AsyncSession):
        self._model_type = model_type
        self._session = session

    @repository_error_handler
    async def create(self, model: ModelType) -> ModelType:
        self._session.add(model)
        await self._session.flush()
        return model

    @repository_error_handler
    async def add_all(self, models: list[ModelType]) -> list[ModelType]:
        self._session.add_all(models)
        await self._session.flush()
        return models

    @repository_error_handler
    async def get_by_id(
        self,
        id: Any,
        *options: _AbstractLoad,
    ) -> ModelType | None:
        if not options:
            return await self._session.get(self._model_type, id)
        stmt = select(self._model_type).filter_by(id=id).options(*options)
        result = await self._session.execute(stmt)
        return result.unique().scalar_one_or_none()

    @repository_error_handler
    async def list(self, *options: _AbstractLoad) -> list[ModelType]:
        stmt = select(self._model_type).options(*options)
        result = await self._session.execute(stmt)
        return list(result.unique().scalars().all())


class BaseWriteRepository(AppendOnlyWriteRepository[ModelType]):
    """AppendOnlyWriteRepository plus update and delete."""

    @repository_error_handler
    async def update(self, model: ModelType) -> ModelType:
        merged = await self._session.merge(model)
        await self._session.flush()
        return merged

    @repository_error_handler
    async def delete(self, model: ModelType) -> None:
        await self._session.delete(model)
        await self._session.flush()
