from datetime import UTC, datetime
from typing import Generic

from sqlalchemy import select
from sqlalchemy.orm.strategy_options import _AbstractLoad

from src.infra.database.data_type.model_type import ModelType
from src.infra.database.decorators import repository_error_handler
from src.infra.database.repositories.mixin.protocol import WriteRepositoryProtocol


class WriteSoftDeleteMixin(Generic[ModelType]):
    @repository_error_handler
    async def soft_delete(
        self: WriteRepositoryProtocol[ModelType],
        model: ModelType,
    ) -> ModelType:
        model.deleted_at = datetime.now(UTC)
        await self._session.flush()
        return model

    @repository_error_handler
    async def list_active(
        self: WriteRepositoryProtocol[ModelType],
        *options: _AbstractLoad,
    ) -> list[ModelType]:
        stmt = (
            select(self._model_type).where(self._model_type.deleted_at.is_(None)).options(*options)
        )
        result = await self._session.execute(stmt)
        return list(result.unique().scalars().all())
