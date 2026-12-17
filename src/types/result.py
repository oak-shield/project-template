from dataclasses import dataclass
from typing import Generic, TypeVar

from src.types.errors import UnwrapError

T = TypeVar("T")
E = TypeVar("E")


class Result(Generic[T, E]):
    """Success or Failure. Consume it with the methods, never with `isinstance` (ARCH-RES-001):

        if result.is_failure():
            return Failure(f"...: {result.unwrap_error()}")
        value = result.unwrap()

    `unwrap()`/`unwrap_error()` are typed, so mypy needs no narrowing.
    """

    def is_success(self) -> bool:
        return isinstance(self, Success)

    def is_failure(self) -> bool:
        return isinstance(self, Failure)

    def unwrap(self) -> T:
        """The value of a Success. Raises UnwrapError on a Failure."""
        raise NotImplementedError

    def unwrap_error(self) -> E:
        """The error of a Failure. Raises UnwrapError on a Success."""
        raise NotImplementedError


@dataclass(frozen=True)
class Success(Result[T, E]):
    value: T

    def unwrap(self) -> T:
        return self.value

    def unwrap_error(self) -> E:
        raise UnwrapError(f"unwrap_error() called on {self!r}")


@dataclass(frozen=True)
class Failure(Result[T, E]):
    error: E

    def unwrap(self) -> T:
        raise UnwrapError(f"unwrap() called on Failure: {self.error!r}")

    def unwrap_error(self) -> E:
        return self.error
