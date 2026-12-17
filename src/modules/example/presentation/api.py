import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: datetime


def example_router(container: Any) -> APIRouter:
    router = APIRouter(tags=["example"])

    @router.get("/notes")
    async def list_notes() -> list[NoteOut]:
        use_case = await container.example.list_notes()
        result = await use_case.perform()
        if result.is_failure():
            raise HTTPException(status_code=400, detail=result.unwrap_error())
        return [NoteOut.model_validate(note) for note in result.unwrap()]

    return router
