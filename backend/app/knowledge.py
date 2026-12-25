"""What an agent knows besides its instructions: PDFs, and questions with answers."""

import asyncio
from datetime import datetime
from pathlib import PurePath
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from .auth import CurrentSession
from .db import tenant
from .embeddings import embed_passages
from .fields import text_field
from .passages import clean, split
from .pdf import Unreadable, read_pdf

router = APIRouter(prefix="/api/agents/{agent_id}/knowledge")

MAX_SOURCES = 50
MAX_DEMO_SOURCES = 10
MAX_PASSAGES = 2000  # for each agent
MAX_PDF_BYTES = 5 * 1024 * 1024

# Reading a PDF keeps the processor busy, and calls need it too. So one at a time, for all of Zuri.
reading = asyncio.Semaphore(1)


class Question(BaseModel):
    question: text_field(200)
    answer: text_field(1000)


class Source(BaseModel):
    id: UUID
    title: str
    answer: str | None
    pages: int | None
    created_at: datetime


COLUMNS = ", ".join(Source.model_fields)


async def _check_room(
    connection: AsyncConnection, agent_id: UUID, new_passages: int = 1, demo: bool = False
) -> None:
    # Locks the agent, so simultaneous requests cannot pass the limit together.
    if (
        await connection.execute(text("SELECT 1 FROM agents WHERE id = :id FOR UPDATE"), {"id": agent_id})
    ).one_or_none() is None:
        raise HTTPException(404, "This agent does not exist. It may have been deleted.")
    count = "SELECT (SELECT count(*) FROM sources WHERE agent_id = :id), (SELECT count(*) FROM passages WHERE agent_id = :id)"
    sources, passages = (await connection.execute(text(count), {"id": agent_id})).one()
    if sources >= (MAX_DEMO_SOURCES if demo else MAX_SOURCES) or passages + new_passages > MAX_PASSAGES:
        raise HTTPException(409, "This agent's knowledge is full. Remove something to add more.")


async def _save_passages(
    connection: AsyncConnection, agent_id: UUID, source_id: UUID, passages: list[str], vectors: list[list[float]]
) -> None:
    await connection.execute(
        text(
            "INSERT INTO passages (agent_id, source_id, content, embedding) "
            "VALUES (:agent, :source, :content, CAST(CAST(:vector AS text) AS vector))"
        ),
        [
            {"agent": agent_id, "source": source_id, "content": content, "vector": str(vector)}
            for content, vector in zip(passages, vectors, strict=True)
        ],
    )


async def _add(connection: AsyncConnection, agent_id: UUID, title: str, answer: str | None, pages: int | None) -> dict:
    row = await connection.execute(
        text(
            "INSERT INTO sources (agent_id, title, answer, pages) VALUES (:agent, :title, :answer, :pages) "
            f"RETURNING {COLUMNS}"
        ),
        {"agent": agent_id, "title": title, "answer": answer, "pages": pages},
    )
    return dict(row.one()._mapping)


async def _receive(request: Request) -> bytes:
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > MAX_PDF_BYTES:
            raise HTTPException(413, "This PDF is too big. The limit is 5 MB.")
    return bytes(content)


def _prepare_pdf(title: str, content: bytes) -> tuple[int, list[str], list[list[float]]]:
    pages = read_pdf(content)
    passages = split("\n".join(pages))
    # The file's name often says what a passage is about, such as "Cake menu".
    return len(pages), passages, embed_passages([f"{title}\n{passage}" for passage in passages])


@router.get("", response_model=list[Source])
async def list_sources(agent_id: UUID, session: CurrentSession):
    async with tenant(session.organization_id) as connection:
        rows = await connection.execute(
            text(f"SELECT {COLUMNS} FROM sources WHERE agent_id = :id ORDER BY created_at, id"), {"id": agent_id}
        )
        return [dict(row._mapping) for row in rows]


@router.post("/pdf", response_model=Source, status_code=201)
async def add_pdf(
    agent_id: UUID, name: Annotated[str, Query(min_length=1, max_length=300)], request: Request, session: CurrentSession
):
    if session.demo:  # reading a PDF is slow work, so not for people we don't know
        raise HTTPException(403, "The demo does not take PDFs. Sign in to add yours.")
    async with tenant(session.organization_id) as connection:
        await _check_room(connection, agent_id)
    content = await _receive(request)
    title = clean(PurePath(name).stem)[:200] or "PDF"
    try:
        async with reading:
            pages, passages, vectors = await asyncio.to_thread(_prepare_pdf, title, content)
    except Unreadable as problem:
        raise HTTPException(422, str(problem)) from None
    async with tenant(session.organization_id) as connection:
        await _check_room(connection, agent_id, len(passages))
        source = await _add(connection, agent_id, f"{title}.pdf", None, pages)
        await _save_passages(connection, agent_id, source["id"], passages, vectors)
    return source


@router.post("/question", response_model=Source, status_code=201)
async def add_question(agent_id: UUID, entry: Question, session: CurrentSession):
    passage = f"{entry.question}\n{entry.answer}"
    async with tenant(session.organization_id) as connection:
        await _check_room(connection, agent_id, demo=session.demo)
        vectors = await asyncio.to_thread(embed_passages, [passage])
        source = await _add(connection, agent_id, entry.question, entry.answer, None)
        await _save_passages(connection, agent_id, source["id"], [passage], vectors)
    return source


@router.put("/question/{source_id}", response_model=Source)
async def change_question(agent_id: UUID, source_id: UUID, entry: Question, session: CurrentSession):
    passage = f"{entry.question}\n{entry.answer}"
    ids = {"id": source_id, "agent": agent_id}
    async with tenant(session.organization_id) as connection:
        row = (
            await connection.execute(
                text(
                    "UPDATE sources SET title = :question, answer = :answer "
                    f"WHERE id = :id AND agent_id = :agent AND answer IS NOT NULL RETURNING {COLUMNS}"
                ),
                {**ids, **entry.model_dump()},
            )
        ).one_or_none()
        if row is None:
            raise HTTPException(404, "This question does not exist. It may have been removed.")
        await connection.execute(text("DELETE FROM passages WHERE source_id = :id"), {"id": source_id})
        vectors = await asyncio.to_thread(embed_passages, [passage])
        await _save_passages(connection, agent_id, source_id, [passage], vectors)
        return dict(row._mapping)


@router.delete("/{source_id}", status_code=204)
async def remove_source(agent_id: UUID, source_id: UUID, session: CurrentSession):
    async with tenant(session.organization_id) as connection:
        await connection.execute(
            text("DELETE FROM sources WHERE id = :id AND agent_id = :agent"), {"id": source_id, "agent": agent_id}
        )
