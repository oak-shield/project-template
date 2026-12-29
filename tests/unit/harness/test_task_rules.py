"""ARCH-TASK-006 on sample tasks: what it flags, and the near misses it doesn't."""

import uuid
from datetime import date
from enum import StrEnum

from dependency_injector.wiring import Provide

from tests.architecture.test_outbox_tasks import non_json_parameters


class Kind(StrEnum):
    A = "A"


async def json_task(
    file_id: str,
    count: int,
    ratio: float,
    force: bool,
    note: str | None,
    ids: list[int],
    extra: dict[str, list[str | None]],
    use_case: object = Provide["example.create_note"],
) -> None: ...


async def non_json_task(
    file_id: uuid.UUID,
    day: date,
    kind: Kind,
    by_id: dict[int, str],
    untyped,  # type: ignore[no-untyped-def]
) -> None: ...


def test_json_types_and_injected_parameters_pass() -> None:
    assert non_json_parameters(json_task) == []


def test_types_a_json_payload_cannot_carry_are_flagged() -> None:
    assert non_json_parameters(non_json_task) == ["file_id", "day", "kind", "by_id", "untyped"]
