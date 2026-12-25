"""Past calls: what was said, how fast the agent replied and what it cost."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from .auth import CurrentSession
from .db import tenant

router = APIRouter(prefix="/api/calls")

PAGE = 50
BARS = 100  # enough for the small drawing of a call in a list


class Turn(BaseModel):
    who: Literal["agent", "caller"]
    text: str
    start: float = Field(validation_alias="from")
    end: float = Field(validation_alias="to")


class Sound(BaseModel):
    agent_sound: list[int]
    caller_sound: list[int]


class ListedCall(Sound):
    id: UUID
    agent_id: UUID
    agent_name: str
    website: str | None  # empty for a test call
    started_at: datetime
    seconds: float
    reply_seconds: float | None


class Call(ListedCall):
    language: str
    cost: float | None
    turns: list[Turn]


SELECT = (
    "SELECT call_id AS id, conversations.agent_id, agents.name AS agent_name, calls.website, started_at, seconds, "
    "reply_seconds, agent_sound, caller_sound, conversations.language, cost, turns FROM conversations "
    "JOIN agents ON agents.id = conversations.agent_id JOIN calls ON calls.id = call_id "
)


def shrink(levels: list[int]) -> list[int]:
    """The same call in at most BARS bars, each the average of its part."""
    if len(levels) <= BARS:
        return levels
    edges = [i * len(levels) // BARS for i in range(BARS + 1)]
    return [round(sum(levels[a:b]) / (b - a)) for a, b in zip(edges, edges[1:])]


@router.get("", response_model=list[ListedCall])
async def list_calls(session: CurrentSession, agent: UUID | None = None, before: datetime | None = None):
    """The newest calls. For the next page, `before` is the start of the last call on this one."""
    async with tenant(session.organization_id) as connection:
        rows = await connection.execute(
            text(
                SELECT + "WHERE (CAST(:agent AS uuid) IS NULL OR conversations.agent_id = :agent) "
                "AND (CAST(:before AS timestamptz) IS NULL OR started_at < :before) "
                f"ORDER BY started_at DESC LIMIT {PAGE}"
            ),
            {"agent": agent, "before": before},
        )
        return [
            {**row._mapping, "agent_sound": shrink(row.agent_sound), "caller_sound": shrink(row.caller_sound)}
            for row in rows
        ]


@router.get("/{call_id}", response_model=Call)
async def get_call(call_id: UUID, session: CurrentSession):
    async with tenant(session.organization_id) as connection:
        row = (await connection.execute(text(SELECT + "WHERE call_id = :id"), {"id": call_id})).one_or_none()
    if row is None:
        raise HTTPException(404, "This call does not exist. Calls are kept for 30 days.")
    return dict(row._mapping)
