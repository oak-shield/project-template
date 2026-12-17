import json
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class TransportResponse:
    status_code: int
    headers: dict[Any, Any]
    text: str
    content: bytes

    def json(self) -> Any:
        return json.loads(self.text)

    @property
    def bytes(self) -> bytes:
        """The body exactly as received (a PDF stays intact; `text` is its decoded form)."""
        return self.content

    def __repr__(self):
        return (
            f"<TransportResponse"
            f"status_code={self.status_code},"
            f"headers={self.headers},"
            f"text={self.text[:500]}>"
        )
