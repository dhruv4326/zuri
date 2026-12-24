import asyncio
import json
from uuid import UUID, uuid4

import pytest
from livekit import api

from app import calls
from app.config import settings
from app.websites import clean_site
from app.worker import answer
from tests.test_agents import BAKERY

SITE = "https://www.rosewoodbakery.in"


@pytest.fixture
async def agent(client, sign_in, owner_db):
    """An agent on a website, and a browser that is not signed in."""
    await owner_db.execute("DELETE FROM calls")
    await sign_in(f"site-owner-{uuid4()}")
    made = await client.post("/api/agents", json={**BAKERY, "websites": [SITE], "visitor_calls_per_hour": 3})
    client.cookies.clear()
    return made.json()["id"]


def call(client, agent, site=SITE, visitor="203.0.113.5"):
    return client.post(f"/api/website/{agent}/call", json={"site": site}, headers={"X-Client-IP": visitor})


@pytest.mark.parametrize(
    ("typed", "site"),
    [
        ("https://www.Example.com/shop?a=1", "example.com"),
        (" shop.example.co.in ", "shop.example.co.in"),
        ("http://localhost:5190", "localhost:5190"),
        ("बेकरी.भारत", "xn--11b9bn8d6a.xn--h2brj9c"),
    ],
)
def test_website_addresses_are_tidied(typed, site):
    assert clean_site(typed) == site


@pytest.mark.parametrize("typed", ["", "bakery", "*.example.com", "a b.com", "https://", "user@example.com", "1.2.3.4"])
def test_other_text_is_refused(typed):
    with pytest.raises(ValueError):
        clean_site(typed)


async def test_button_shows_only_on_allowed_websites(client, agent):
    allowed = await client.get(f"/api/website/{agent}", headers={"Origin": "https://rosewoodbakery.in"})
    assert allowed.headers["access-control-allow-origin"] == "https://rosewoodbakery.in"
    assert allowed.json()["name"] == BAKERY["name"] and "instructions" not in allowed.json()
    for origin in ("https://copycat.example", "https://rosewoodbakery.in.copycat.example", "null"):
        refused = await client.get(f"/api/website/{agent}", headers={"Origin": origin})
        assert refused.status_code == 403 and "access-control-allow-origin" not in refused.headers
    assert (await client.get(f"/api/website/{uuid4()}", headers={"Origin": SITE})).status_code == 403


async def test_visitor_can_call_and_the_agent_answers(client, agent, owner_db):
    response = await call(client, agent)
    claims = api.TokenVerifier(settings.livekit_api_key, settings.livekit_api_secret).verify(response.json()["token"])
    job = json.loads(claims.room_config.agents[0].metadata)
    assert (await answer(UUID(job["organization"]), UUID(job["call"]))).greeting == BAKERY["greeting"]
    row = await owner_db.fetchrow("SELECT website, visitor FROM calls")
    assert row["website"] == "rosewoodbakery.in" and b"203.0.113.5" not in row["visitor"]


async def test_other_websites_cannot_call(client, agent):
    assert (await call(client, agent, "https://copycat.example")).status_code == 403
    assert (await call(client, uuid4())).status_code == 403


async def test_each_visitor_has_an_hourly_limit(client, agent, owner_db):
    answers = await asyncio.gather(*(call(client, agent) for _ in range(5)))
    assert sorted(a.status_code for a in answers) == [200] * 3 + [429] * 2
    assert (await call(client, agent, visitor="203.0.113.6")).status_code == 200
    await owner_db.execute("UPDATE calls SET created_at = created_at - interval '61 minutes'")
    assert (await call(client, agent)).status_code == 200
    assert await owner_db.fetchval("SELECT count(*) FROM calls WHERE visitor IS NOT NULL") == 1  # old ones forgotten


async def test_agent_has_a_daily_limit_and_shares_the_customers(client, sign_in, agent, owner_db, monkeypatch):
    await owner_db.execute("UPDATE agents SET calls_per_day = 2 WHERE id = $1", UUID(agent))
    statuses = [(await call(client, agent, visitor=f"203.0.113.{n}")).status_code for n in range(3)]
    assert statuses == [200, 200, 429]
    await owner_db.execute("UPDATE agents SET calls_per_day = 50, language = 'hi' WHERE id = $1", UUID(agent))
    monkeypatch.setattr(calls.settings, "max_calls_per_day", 2)
    refused = await call(client, agent, visitor="203.0.113.9")
    assert refused.status_code == 429 and "कल" in refused.json()["detail"]


async def test_one_ipv6_home_counts_as_one_visitor(client, agent):
    statuses = [(await call(client, agent, visitor=f"2001:db8:1:2::{n}")).status_code for n in range(1, 5)]
    assert statuses == [200, 200, 200, 429]


@pytest.mark.parametrize(
    "change",
    [{"websites": ["not a site"]}, {"websites": ["a.com"] * 11}, {"calls_per_day": 0}, {"button_color": "red;}"}],
)
async def test_bad_website_settings_are_refused(client, sign_in, change):
    await sign_in("settings")
    assert (await client.post("/api/agents", json={**BAKERY, **change})).status_code == 422


async def test_usage_is_shown(client, sign_in, agent, owner_db):
    await sign_in(f"usage-{uuid4()}")
    mine = (await client.post("/api/agents", json=BAKERY)).json()["id"]
    await client.post(f"/api/agents/{mine}/call")
    me = (await client.get("/api/me")).json()
    assert (me["calls_today"], me["calls_per_day"]) == (1, settings.max_calls_per_day)
    [listed] = (await client.get("/api/agents")).json()
    assert listed["calls_this_week"] == 1
