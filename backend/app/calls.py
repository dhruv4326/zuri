"""Starts a call: checks the limits, then gives the browser a pass to one LiveKit room."""

import json
from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from livekit import api
from sqlalchemy import text

from .auth import CurrentSession
from .config import settings
from .db import tenant


def _calls_ready() -> None:
    if not (settings.livekit_url and settings.livekit_api_key and settings.livekit_api_secret):
        raise HTTPException(503, "Calls are not set up yet.")


CallsReady = Depends(_calls_ready)

router = APIRouter(prefix="/api/agents")

PROBLEMS = {
    "no_agent": (404, "This agent does not exist. It may have been deleted."),
    "customer_limit": (429, f"You have used today's {settings.max_calls_per_day} calls. Try again tomorrow."),
    "demo_visitor_limit": (
        429,
        f"You have used your {settings.demo_calls_per_visitor} demo calls for today. Sign in to make more.",
    ),
    "demo_limit": (429, "All of today's demo calls have been used. Sign in to call an agent of your own."),
    "platform_limit": (429, "Zuri has reached its call limit for today. Try again tomorrow."),
}


def call_pass(call_id: UUID, organization_id: UUID, demo: bool = False) -> dict:
    # LiveKit passes this to the voice agent. The browser cannot change it, because the token is signed.
    job = json.dumps({"call": str(call_id), "organization": str(organization_id)})
    token = (
        api.AccessToken(settings.livekit_api_key, settings.livekit_api_secret)
        .with_identity("caller")
        .with_ttl(timedelta(minutes=2))  # time to connect, not the length of the call
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=f"call-{call_id}",
                can_publish_sources=["microphone"],
                can_publish_data=False,
            )
        )
        .with_room_config(
            api.RoomConfiguration(
                empty_timeout=30,
                departure_timeout=5,
                max_participants=2,
                agents=[api.RoomAgentDispatch(agent_name=settings.worker_name, metadata=job)],
            )
        )
        .to_jwt()
    )
    max_seconds = settings.demo_call_seconds if demo else settings.max_call_seconds
    return {"url": settings.livekit_url, "token": token, "max_seconds": max_seconds}


@router.post("/{agent_id}/call", dependencies=[CallsReady])
async def start_call(agent_id: UUID, session: CurrentSession):
    async with tenant(session.organization_id) as connection:
        call = (
            await connection.execute(
                text("SELECT * FROM start_call(:agent, :customer, :platform, :demo_visitor, :demo)"),
                {
                    "agent": agent_id,
                    "customer": settings.max_calls_per_day,
                    "platform": settings.max_calls_per_day_total,
                    "demo_visitor": settings.demo_calls_per_visitor,
                    "demo": settings.demo_calls_per_day,
                },
            )
        ).one()
    if call.problem:
        raise HTTPException(*PROBLEMS[call.problem])
    return call_pass(call.call_id, session.organization_id, session.demo)
