import asyncio
import json
from uuid import UUID, uuid4

import pytest
from livekit import api
from sqlalchemy import text

from app import calls, demo
from app.agents import MAX_DEMO_AGENTS
from app.config import settings
from app.db import engine, tenant
from app.worker import answer
from tests.test_agents import BAKERY


@pytest.fixture(autouse=True)
async def no_demos(owner_db):
    await owner_db.execute("DELETE FROM calls")
    await owner_db.execute("DELETE FROM organizations WHERE demo")


async def open_demo(client, visitor="203.0.113.5"):
    client.cookies.clear()
    return await client.post("/api/demo", headers={"X-Client-IP": visitor})


async def bakery(client) -> str:
    return (await client.get("/api/agents")).json()[0]["id"]


async def test_demo_opens_with_samples(client):
    response = await open_demo(client)
    assert response.status_code == 204 and "Max-Age=86400" in response.headers["set-cookie"]
    me = (await client.get("/api/me")).json()
    assert me["demo"] and (me["calls_today"], me["calls_per_day"]) == (0, settings.demo_calls_per_visitor)

    agents = (await client.get("/api/agents")).json()
    assert [a["name"] for a in agents] == ["Rosewood Bakery", "City Dental Clinic"]
    assert all(a["last_call"] for a in agents)
    sources = (await client.get(f"/api/agents/{agents[0]['id']}/knowledge")).json()
    assert [s["title"] for s in sources] == [question for question, _ in demo.KNOWLEDGE]

    listed = (await client.get("/api/calls")).json()
    assert len(listed) == len(demo.CALLS)
    first = (await client.get(f"/api/calls/{listed[0]['id']}")).json()
    assert first["turns"][1]["text"] == "Do you have eggless cakes?" and first["reply_seconds"] > 1.5


async def test_each_visitor_gets_a_separate_demo(client):
    await open_demo(client)
    mine = await bakery(client)
    await open_demo(client)
    assert await bakery(client) != mine
    assert (await client.get(f"/api/agents/{mine}")).status_code == 404


async def test_a_new_demo_gives_no_extra_calls(client, sign_in):
    for _ in range(settings.demo_calls_per_visitor):
        await open_demo(client)
        assert (await client.post(f"/api/agents/{await bakery(client)}/call")).status_code == 200
    await open_demo(client)
    refused = await client.post(f"/api/agents/{await bakery(client)}/call")
    assert refused.status_code == 429 and "your 3 demo calls" in refused.json()["detail"]
    await open_demo(client, visitor="203.0.113.6")
    assert (await client.post(f"/api/agents/{await bakery(client)}/call")).status_code == 200


async def test_calls_at_the_same_moment_cannot_pass_the_limit(client):
    await open_demo(client)
    agent = await bakery(client)
    answers = await asyncio.gather(*(client.post(f"/api/agents/{agent}/call") for _ in range(6)))
    assert sorted(a.status_code for a in answers) == [200] * 3 + [429] * 3


async def test_all_demos_share_a_limit_that_customers_do_not(client, sign_in, monkeypatch):
    monkeypatch.setattr(calls.settings, "demo_calls_per_day", 1)
    statuses = []
    for n in (1, 2):
        await open_demo(client, visitor=f"203.0.113.{n}")
        statuses.append((await client.post(f"/api/agents/{await bakery(client)}/call")).status_code)
    assert statuses == [200, 429]
    await sign_in(f"customer-{uuid4()}")
    agent = (await client.post("/api/agents", json=BAKERY)).json()["id"]
    assert (await client.post(f"/api/agents/{agent}/call")).status_code == 200
    # Demos still count towards the limit for all of Zuri.
    monkeypatch.setattr(calls.settings, "max_calls_per_day_total", 2)
    assert "Zuri has reached" in (await client.post(f"/api/agents/{agent}/call")).json()["detail"]


async def test_demo_calls_are_shorter(client):
    await open_demo(client)
    started = (await client.post(f"/api/agents/{await bakery(client)}/call")).json()
    assert started["max_seconds"] == settings.demo_call_seconds
    claims = api.TokenVerifier(settings.livekit_api_key, settings.livekit_api_secret).verify(started["token"])
    job = json.loads(claims.room_config.agents[0].metadata)
    answered = await answer(UUID(job["organization"]), UUID(job["call"]))
    assert answered.demo and answered.has_knowledge


async def test_demo_agents_do_not_work_on_websites(client):
    await open_demo(client)
    agent = await bakery(client)
    site = "https://rosewoodbakery.example"
    assert (await client.get(f"/api/website/{agent}", headers={"Origin": site})).status_code == 403
    assert (await client.post(f"/api/website/{agent}/call", json={"site": site})).status_code == 403


async def test_demo_is_small(client, monkeypatch):
    await open_demo(client)
    made = [(await client.post("/api/agents", json=BAKERY)).status_code for _ in range(MAX_DEMO_AGENTS - 1)]
    assert made == [201] * (MAX_DEMO_AGENTS - 2) + [409]
    agent = (await client.get("/api/agents")).json()[0]["id"]
    refused = await client.post(f"/api/agents/{agent}/knowledge/pdf?name=a.pdf", content=b"%PDF-")
    assert refused.status_code == 403 and "Sign in" in refused.json()["detail"]
    monkeypatch.setattr("app.knowledge.MAX_DEMO_SOURCES", 1)
    entry = {"question": "Is there parking?", "answer": "Yes."}
    statuses = [(await client.post(f"/api/agents/{agent}/knowledge/question", json=entry)).status_code for _ in range(2)]
    assert statuses == [201, 409]


async def test_opening_demos_is_limited(client, monkeypatch, owner_db):
    monkeypatch.setattr(demo, "PER_VISITOR", 2)
    monkeypatch.setattr(demo, "PER_DAY", 3)
    statuses = [(await open_demo(client)).status_code for _ in range(3)]
    statuses += [(await open_demo(client, f"203.0.113.{n}")).status_code for n in (7, 8)]
    assert statuses == [204, 204, 429, 204, 429]
    assert "set-cookie" not in (await open_demo(client)).headers
    assert await owner_db.fetchval("SELECT count(*) FROM organizations WHERE demo") == 3


async def test_old_demos_are_deleted_and_customers_are_not(client, sign_in, owner_db):
    await sign_in(f"stays-{uuid4()}")
    await owner_db.execute("UPDATE organizations SET created_at = now() - interval '1 year' WHERE NOT demo")
    customers = await owner_db.fetchval("SELECT count(*) FROM organizations WHERE NOT demo")
    await open_demo(client)
    await client.post(f"/api/agents/{await bakery(client)}/call")
    await owner_db.execute("UPDATE organizations SET created_at = now() - interval '47 hours' WHERE demo")
    for left, age in ((1, "47 hours"), (0, "49 hours")):
        await owner_db.execute(f"UPDATE organizations SET created_at = now() - interval '{age}' WHERE demo")
        async with engine.begin() as connection:
            await connection.execute(text("SELECT forget_old_demos()"))
        assert await owner_db.fetchval("SELECT count(*) FROM organizations WHERE demo") == left
    assert await owner_db.fetchval("SELECT count(*) FROM calls") == 0
    assert await owner_db.fetchval("SELECT count(*) FROM organizations WHERE NOT demo") == customers


async def test_customers_cannot_add_sample_calls(client, sign_in, owner_db):
    await sign_in(f"no-samples-{uuid4()}")
    agent = UUID((await client.post("/api/agents", json=BAKERY)).json()["id"])
    organization = await owner_db.fetchval("SELECT organization_id FROM agents WHERE id = $1", agent)
    async with tenant(organization) as connection:
        added = await connection.execute(text("SELECT add_sample_call(:id, NULL, interval '2 days')"), {"id": agent})
        assert added.scalar() is None


async def test_other_websites_cannot_open_a_demo(client):
    assert (await client.post("/api/demo", headers={"Origin": "https://evil.example"})).status_code == 403
