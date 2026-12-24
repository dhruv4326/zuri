import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.agents import MAX_AGENTS
from app.db import tenant

BAKERY = {
    "name": "Bakery",
    "language": "en",
    "voice": "priya",
    "greeting": "Hello, Rosewood Bakery.",
    "instructions": "Answer questions about opening hours.",
}


async def test_create_change_and_delete(client, sign_in):
    await sign_in("maker")
    created = await client.post("/api/agents", json={**BAKERY, "name": "  Bakery  "})
    assert created.status_code == 201
    agent = created.json()
    assert BAKERY.items() <= agent.items() and agent["websites"] == []

    changed = {**BAKERY, "name": "बेकरी", "language": "hi", "greeting": "नमस्ते!"}
    assert (await client.put(f"/api/agents/{agent['id']}", json=changed)).status_code == 200
    assert (await client.get(f"/api/agents/{agent['id']}")).json() == {**agent, **changed}
    assert [a["name"] for a in (await client.get("/api/agents")).json()] == ["बेकरी"]

    assert (await client.delete(f"/api/agents/{agent['id']}")).status_code == 204
    assert (await client.delete(f"/api/agents/{agent['id']}")).status_code == 404
    assert (await client.get("/api/agents")).json() == []


async def test_another_customer_cannot_touch_an_agent(client, sign_in):
    await sign_in("first")
    agent = (await client.post("/api/agents", json=BAKERY)).json()
    url = f"/api/agents/{agent['id']}"

    await sign_in("second")
    assert (await client.get("/api/agents")).json() == []
    refused = [await client.get(url), await client.put(url, json={**BAKERY, "name": "x"}), await client.delete(url)]
    missing = await client.get(f"/api/agents/{uuid4()}")
    assert all((r.status_code, r.json()) == (404, missing.json()) for r in refused)

    await sign_in("first")
    assert (await client.get(url)).json() == agent


async def test_database_refuses_rows_for_another_customer(owner_db):
    one, two = [
        await owner_db.fetchval("INSERT INTO organizations (name) VALUES ($1) RETURNING id", name) for name in "ab"
    ]
    insert = text(
        "INSERT INTO agents (organization_id, name, language, voice, greeting, instructions) "
        "VALUES (:org, 'x', 'en', 'priya', 'x', 'x')"
    )
    async with tenant(one) as connection:
        await connection.execute(insert, {"org": one})
    for statement, values in [(insert, {"org": two}), (text("UPDATE agents SET organization_id = :org"), {"org": two})]:
        with pytest.raises(DBAPIError, match="row-level security"):
            async with tenant(one) as connection:
                await connection.execute(statement, values)


@pytest.mark.parametrize(
    "change",
    [
        {"name": "   "},
        {"name": "x" * 61},
        {"language": "fr"},
        {"voice": "robot"},
        {"greeting": ""},
        {"instructions": "x" * 8001},
        {"instructions": "a\0b"},
    ],
)
async def test_bad_input_is_refused(client, sign_in, change):
    await sign_in("careless")
    assert (await client.post("/api/agents", json={**BAKERY, **change})).status_code == 422


async def test_limit_holds_for_simultaneous_requests(client, sign_in):
    await sign_in("busy")
    answers = await asyncio.gather(*(client.post("/api/agents", json=BAKERY) for _ in range(MAX_AGENTS + 4)))
    assert sorted(a.status_code for a in answers) == [201] * MAX_AGENTS + [409] * 4


async def test_signed_out_people_are_refused(client):
    assert (await client.get("/api/agents")).status_code == 401
    assert (await client.post("/api/agents", json=BAKERY)).status_code == 401
