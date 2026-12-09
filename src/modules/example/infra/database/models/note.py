from sqlalchemy import String
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from src.infra.database.models.timestamp import TimestampMixin
from src.modules.example.infra.database.models.base import ExampleModel


class NoteModel(ExampleModel, TimestampMixin):
    @declared_attr.directive
    def __tablename__(cls) -> str:
        return f"{cls.get_table_prefix()}note"

    title: Mapped[str] = mapped_column(String(200))
