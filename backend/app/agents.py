"""Create, read, change and delete the current customer's agents."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import AfterValidator, BaseModel, Field, StringConstraints
from sqlalchemy import text

from .auth import CurrentSession
from .db import tenant
from .voices import VOICES
from .websites import Site

router = APIRouter(prefix="/api/agents")

MAX_AGENTS = 20


def _known_voice(voice: str) -> str:
    if voice not in VOICES:
        raise ValueError("Choose a voice from the list")
    return voice


def _no_nul(value: str) -> str:
    if "\0" in value:  # Postgres cannot store it
        raise ValueError("Remove the unreadable character")
    return value


def _text(limit: int):
    return Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=limit), AfterValidator(_no_nul)
    ]


class AgentInput(BaseModel):
    name: _text(60)
    language: Literal["en", "hi"]
    voice: Annotated[str, AfterValidator(_known_voice)]
    greeting: _text(300)
    instructions: _text(8000)
    websites: Annotated[list[Site], Field(max_length=10)] = []
    calls_per_day: Annotated[int, Field(ge=1, le=1000)] = 20
    visitor_calls_per_hour: Annotated[int, Field(ge=1, le=100)] = 5
    button_color: Annotated[str, Field(pattern=r"^#[0-9a-f]{6}$")] = "#0c5f4c"


class Agent(AgentInput):
    id: UUID


class ListedAgent(Agent):
    calls_this_week: int


FIELDS = list(AgentInput.model_fields)
COLUMNS = ", ".join(["id", *FIELDS])


def _found(row) -> dict:
    # Another customer's agent looks exactly like one that does not exist.
    if row is None:
        raise HTTPException(404, "This agent does not exist. It may have been deleted.")
    return dict(row._mapping)


@router.get("/voices")
async def voices(_: CurrentSession):
    return [{"id": name, "gender": voice.gender} for name, voice in VOICES.items()]


@router.get("", response_model=list[ListedAgent])
async def list_agents(session: CurrentSession):
    async with tenant(session.organization_id) as connection:
        rows = await connection.execute(
            text(
                f"SELECT {COLUMNS}, (SELECT count(*) FROM calls WHERE agent_id = agents.id "
                "AND calls.created_at > now() - interval '7 days') AS calls_this_week "
                "FROM agents ORDER BY created_at DESC, id"
            )
        )
        return [dict(row._mapping) for row in rows]


@router.post("", response_model=Agent, status_code=201)
async def create_agent(agent: AgentInput, session: CurrentSession):
    async with tenant(session.organization_id) as connection:
        # One at a time per customer, so simultaneous requests cannot pass the limit together.
        await connection.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"agents:{session.organization_id}"},
        )
        if (await connection.execute(text("SELECT count(*) FROM agents"))).scalar_one() >= MAX_AGENTS:
            raise HTTPException(409, f"You can have up to {MAX_AGENTS} agents. Delete one to add another.")
        row = await connection.execute(
            text(
                f"INSERT INTO agents ({', '.join(FIELDS)}) VALUES (:{', :'.join(FIELDS)}) RETURNING {COLUMNS}"
            ),
            agent.model_dump(),
        )
        return dict(row.one()._mapping)


@router.get("/{agent_id}", response_model=Agent)
async def get_agent(agent_id: UUID, session: CurrentSession):
    async with tenant(session.organization_id) as connection:
        row = await connection.execute(text(f"SELECT {COLUMNS} FROM agents WHERE id = :id"), {"id": agent_id})
        return _found(row.one_or_none())


@router.put("/{agent_id}", response_model=Agent)
async def update_agent(agent_id: UUID, agent: AgentInput, session: CurrentSession):
    async with tenant(session.organization_id) as connection:
        row = await connection.execute(
            text(
                f"UPDATE agents SET {', '.join(f'{field} = :{field}' for field in FIELDS)}, updated_at = now() "
                f"WHERE id = :id RETURNING {COLUMNS}"
            ),
            {**agent.model_dump(), "id": agent_id},
        )
        return _found(row.one_or_none())


@router.delete("/{agent_id}", status_code=204)
async def delete_agent(agent_id: UUID, session: CurrentSession):
    async with tenant(session.organization_id) as connection:
        row = await connection.execute(text("DELETE FROM agents WHERE id = :id RETURNING id"), {"id": agent_id})
        _found(row.one_or_none())
