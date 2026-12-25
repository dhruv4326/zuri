"""Create, read, change and delete the current customer's agents."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy import text

from .auth import CurrentSession
from .db import tenant
from .fields import text_field
from .history import Sound, shrink
from .voices import VOICES
from .websites import Site

router = APIRouter(prefix="/api/agents")

MAX_AGENTS = 20
MAX_DEMO_AGENTS = 5


def _known_voice(voice: str) -> str:
    if voice not in VOICES:
        raise ValueError("Choose a voice from the list")
    return voice


class AgentInput(BaseModel):
    name: text_field(60)
    language: Literal["en", "hi"]
    voice: Annotated[str, AfterValidator(_known_voice)]
    greeting: text_field(300)
    instructions: text_field(8000)
    websites: Annotated[list[Site], Field(max_length=10)] = []
    calls_per_day: Annotated[int, Field(ge=1, le=1000)] = 20
    visitor_calls_per_hour: Annotated[int, Field(ge=1, le=100)] = 5
    button_color: Annotated[str, Field(pattern=r"^#[0-9a-f]{6}$")] = "#0c5f4c"


class Agent(AgentInput):
    id: UUID


class ListedAgent(Agent):
    calls_this_week: int
    last_call: Sound | None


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
                "AND calls.created_at > now() - interval '7 days') AS calls_this_week, "
                "agent_sound, caller_sound FROM agents LEFT JOIN LATERAL (SELECT agent_sound, caller_sound "
                "FROM conversations WHERE agent_id = agents.id ORDER BY started_at DESC LIMIT 1) last ON true "
                "ORDER BY created_at DESC, id"
            )
        )
        return [
            {
                **row._mapping,
                "last_call": row.agent_sound
                and {"agent_sound": shrink(row.agent_sound), "caller_sound": shrink(row.caller_sound)},
            }
            for row in rows
        ]


@router.post("", response_model=Agent, status_code=201)
async def create_agent(agent: AgentInput, session: CurrentSession):
    limit = MAX_DEMO_AGENTS if session.demo else MAX_AGENTS
    async with tenant(session.organization_id) as connection:
        # One at a time per customer, so simultaneous requests cannot pass the limit together.
        await connection.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"agents:{session.organization_id}"},
        )
        if (await connection.execute(text("SELECT count(*) FROM agents"))).scalar_one() >= limit:
            raise HTTPException(409, f"You can have up to {limit} agents. Delete one to add another.")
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
