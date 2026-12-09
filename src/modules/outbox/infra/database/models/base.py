from src.infra.database.models.base import BaseModel


class OutboxModel(BaseModel):
    __abstract__ = True

    @staticmethod
    def get_table_prefix() -> str:
        return "outbox_"
