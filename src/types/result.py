from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")
E = TypeVar("E")


class Result(Generic[T, E]):
    def is_success(self) -> bool:
        return isinstance(self, Success)

    def is_failure(self) -> bool:
        return isinstance(self, Failure)


@dataclass(frozen=True)
class Success(Result[T, E]):
    value: T


@dataclass(frozen=True)
class Failure(Result[T, E]):
    error: E
