from typing import TypeVar

from src.infra.database.models.base import BaseModel

ModelType = TypeVar("ModelType", bound=BaseModel)
