from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.infra.database.data_type.model_type import ModelType


class WriteRepositoryProtocol(Protocol[ModelType]):
    _model_type: type[ModelType]
    _session: AsyncSession


class ReadRepositoryProtocol(Protocol[ModelType]):
    _model_type: type[ModelType]
    _session_factory: async_sessionmaker[AsyncSession]
