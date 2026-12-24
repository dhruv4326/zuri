import asyncio
import json
from uuid import UUID, uuid4

import pytest
from livekit import api
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app import calls
from app.config import settings
from app.db import tenant
from app.worker import answer, hang_up
from tests.test_agents import BAKERY


@pytest.fixture
async def agent_url(client, sign_in, owner_db):
    await owner_db.execute("DELETE FROM calls")
    await sign_in(f"caller-{uuid4()}")
    return f"/api/agents/{(await client.post('/api/agents', json=BAKERY)).json()['id']}"


def read(response):
    claims = api.TokenVerifier(settings.livekit_api_key, settings.livekit_api_secret).verify(response.json()["token"])
    [dispatch] = claims.room_config.agents
    job = json.loads(dispatch.metadata)
    return claims, dispatch, UUID(job["organization"]), UUID(job["call"])


async def test_pass_is_for_one_room_and_the_microphone_only(client, agent_url):
    claims, dispatch, _, call = read(await client.post(f"{agent_url}/call"))
    assert claims.video.room == f"call-{call}"
    assert claims.video.can_publish_sources == ["microphone"]
    assert not claims.video.can_publish_data and not claims.video.room_admin
    assert dispatch.agent_name == "zuri-dev"


async def test_a_call_is_answered_once_and_then_ended(client, agent_url, owner_db):
    _, _, organization, call = read(await client.post(f"{agent_url}/call"))
    assert (await answer(organization, call)).greeting == BAKERY["greeting"]
    assert await answer(organization, call) is None
    await hang_up(organization, call)
    row = await owner_db.fetchrow("SELECT answered_at, ended_at FROM calls WHERE id = $1", call)
    assert row["answered_at"] and row["ended_at"]


async def test_another_customer_cannot_call_or_answer(client, sign_in, agent_url):
    _, _, _, call = read(await client.post(f"{agent_url}/call"))
    await sign_in("stranger")
    assert (await client.post(f"{agent_url}/call")).status_code == 404
    assert await answer(uuid4(), call) is None


async def test_customer_limit_holds_for_simultaneous_calls_and_after_deleting(client, agent_url, monkeypatch):
    monkeypatch.setattr(calls.settings, "max_calls_per_day", 3)
    answers = await asyncio.gather(*(client.post(f"{agent_url}/call") for _ in range(6)))
    assert sorted(a.status_code for a in answers) == [200] * 3 + [429] * 3
    # Deleting the agent must not reset the count.
    await client.delete(agent_url)
    other = (await client.post("/api/agents", json=BAKERY)).json()["id"]
    assert (await client.post(f"/api/agents/{other}/call")).status_code == 429


async def test_platform_limit_counts_every_customer(client, sign_in, agent_url, monkeypatch):
    monkeypatch.setattr(calls.settings, "max_calls_per_day_total", 1)
    assert (await client.post(f"{agent_url}/call")).status_code == 200
    await sign_in("next-customer")
    agent = (await client.post("/api/agents", json=BAKERY)).json()["id"]
    refused = await client.post(f"/api/agents/{agent}/call")
    assert (refused.status_code, "Zuri has reached" in refused.json()["detail"]) == (429, True)


@pytest.mark.parametrize("query", ["DELETE FROM calls", "INSERT INTO calls (organization_id) VALUES (:id)"])
async def test_app_cannot_get_around_the_limits(query):
    with pytest.raises(DBAPIError, match="permission denied"):
        async with tenant(uuid4()) as connection:
            await connection.execute(text(query), {"id": uuid4()} if ":id" in query else {})


async def test_signed_out_people_cannot_call(client):
    assert (await client.post(f"/api/agents/{uuid4()}/call")).status_code == 401
