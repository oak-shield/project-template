from dataclasses import dataclass
from typing import Generic, TypeVar

ItemType = TypeVar("ItemType")


@dataclass(frozen=True, slots=True)
class Page(Generic[ItemType]):
    items: list[ItemType]
    total: int
    limit: int
    offset: int

    @property
    def has_next(self) -> bool:
        return self.offset + len(self.items) < self.total
