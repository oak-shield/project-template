import pytest

from src.types.errors import UnwrapError
from src.types.result import Failure, Result, Success


def test_success_unwraps_its_value() -> None:
    result: Result[int, str] = Success(1)

    assert result.is_success()
    assert not result.is_failure()
    assert result.unwrap() == 1


def test_failure_unwraps_its_error() -> None:
    result: Result[int, str] = Failure("boom")

    assert result.is_failure()
    assert not result.is_success()
    assert result.unwrap_error() == "boom"


def test_unwrap_on_a_failure_raises_with_the_error() -> None:
    with pytest.raises(UnwrapError, match="boom"):
        Failure("boom").unwrap()


def test_unwrap_error_on_a_success_raises() -> None:
    with pytest.raises(UnwrapError, match="Success"):
        Success(1).unwrap_error()
