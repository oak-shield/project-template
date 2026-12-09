"""E2E: `GET /example/notes` through the FastAPI app (read replica session factory)."""

from collections.abc import AsyncIterator

import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, insert
from sqlalchemy.ext.asyncio import AsyncEngine

from src.modules.example.infra.database.models import NoteModel


@pytest_asyncio.fixture
async def api(app: FastAPI, database: AsyncEngine) -> AsyncIterator[AsyncClient]:
    # The route reads through the read replica, so rows must be committed (not in a SAVEPOINT).
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    async with database.begin() as conn:
        await conn.execute(delete(NoteModel))


class TestListNotes:
    async def test_lists_committed_notes(self, api: AsyncClient, database: AsyncEngine) -> None:
        async with database.begin() as conn:
            await conn.execute(insert(NoteModel), [{"title": "first"}, {"title": "second"}])

        response = await api.get("/example/notes")

        assert response.status_code == 200
        assert sorted(note["title"] for note in response.json()) == ["first", "second"]
