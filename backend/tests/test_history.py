import json
from datetime import datetime
from uuid import uuid4

import numpy as np
import pytest
from livekit import rtc
from livekit.agents import llm
from livekit.agents.metrics import LLMModelUsage, STTModelUsage, TTSModelUsage
from sqlalchemy import text

from app import call_record
from app.call_record import CallRecord
from app.cost import cost
from app.db import tenant
from app.history import BARS, PAGE, shrink
from app.worker import save
from tests.test_agents import BAKERY
from tests.test_calls import agent_url, read  # noqa: F401 (a fixture)

START = 1_000_000.0


def sound(seconds: float, loud: float = 0.3) -> rtc.AudioFrame:
    samples = (np.ones(int(seconds * 24000)) * loud * 32767).astype(np.int16)
    return rtc.AudioFrame(samples.tobytes(), 24000, 1, len(samples))


def said(role: str, words: str, start: float, stop: float, **metrics) -> llm.ChatMessage:
    times = {"started_speaking_at": START + start, "stopped_speaking_at": START + stop, **metrics}
    return llm.ChatMessage(role=role, content=[words], metrics=times)


@pytest.fixture
def clock(monkeypatch):
    def at(seconds: float) -> None:
        monkeypatch.setattr(call_record.time, "time", lambda: START + seconds)

    at(0)
    return at


@pytest.fixture
def record(clock):
    """Agent 0 to 2 s, caller 3 to 4 s, agent 5.5 to 6.5 s and cut off, caller hangs up at 7 s."""
    record = CallRecord()
    record.start()
    record.new_reply()
    record.hear_reply(sound(2))
    record.add_message(said("assistant", "Hello!", 0, 2))
    clock(4)
    record.hear_caller(sound(1))
    record.add_message(said("user", "Do you have eggless cakes?", 3, 4))
    record.new_reply()
    record.hear_reply(sound(9))
    clock(7)
    record.add_message(said("assistant", "Yes, they", 5.5, 6.5, e2e_latency=1.5))
    record.end()
    clock(12)  # LiveKit takes a while to close the room
    record.end()
    return record


def test_the_record_shows_who_spoke_when(record):
    row = record.row()
    assert row["seconds"] == 7 and row["reply_seconds"] == 1.5
    assert [(t["who"], t["from"], t["to"]) for t in json.loads(row["turns"])] == [
        ("agent", 0, 2), ("caller", 3, 4), ("agent", 5.5, 6.5),
    ]  # fmt: skip
    agent, caller = row["agent_sound"], row["caller_sound"]
    assert len(agent) == len(caller) == 71
    assert all(agent[1:19]) and not any(agent[22:55]) and all(agent[56:64]) and not any(agent[67:])
    assert not any(caller[:29]) and all(caller[31:39]) and not any(caller[42:])


def test_silence_is_not_drawn():
    record = CallRecord()
    record.start()
    record.new_reply()
    record.hear_reply(sound(1, loud=0.001))
    record.add_message(llm.ChatMessage(role="assistant", content=["…"]))
    record.end()
    assert not any(record.row()["agent_sound"])


def test_cost():
    usage = [
        LLMModelUsage(provider="a", model="claude-haiku-5-5", input_tokens=1_000_000, input_cached_tokens=500_000, output_tokens=100_000),
        TTSModelUsage(provider="s", model="lightning_v3.1_pro", characters_count=10_000),
        STTModelUsage(provider="s", model="pulse", audio_duration=60),
    ]  # fmt: skip
    assert cost(usage) == pytest.approx(0.05 + 0.005 + 0.05 + 0.195 + 0.004)
    assert cost([*usage, TTSModelUsage(provider="x", model="new")]) is None


def test_shrink_keeps_the_shape():
    assert shrink([1, 2, 3]) == [1, 2, 3]
    small = shrink([0] * 500 + [80] * 500)
    assert len(small) == BARS and small[:50] == [0] * 50 and small[50:] == [80] * 50


async def test_a_call_is_kept_and_can_be_read(client, agent_url, record):  # noqa: F811
    _, _, organization, call = read(await client.post(f"{agent_url}/call"))
    assert (await client.get("/api/calls")).json() == []
    assert (await client.get(f"/api/calls/{call}")).status_code == 404
    await _save_now(organization, call, record)

    [listed] = (await client.get("/api/calls")).json()
    assert listed["id"] == str(call) and listed["agent_name"] == BAKERY["name"] and listed["website"] is None
    assert (await client.get("/api/calls", params={"agent": str(uuid4())})).json() == []
    full = (await client.get(f"/api/calls/{call}")).json()
    assert full["cost"] == pytest.approx(0.0123) and full["reply_seconds"] == 1.5 and full["language"] == "en"
    assert full["turns"][1] == {"who": "caller", "text": "Do you have eggless cakes?", "start": 3, "end": 4}
    [agent] = (await client.get("/api/agents")).json()
    assert agent["last_call"]["agent_sound"] == listed["agent_sound"]


async def _save_now(organization, call, record):
    record.started_at = datetime.now().timestamp()  # the clock fixture holds time.time()
    record.ended_at = record.started_at + 7
    await save(organization, call, "en", record, 0.0123)


async def test_other_customers_cannot_read_it(client, sign_in, agent_url, record):  # noqa: F811
    _, _, organization, call = read(await client.post(f"{agent_url}/call"))
    await _save_now(organization, call, record)
    await sign_in(f"stranger-{uuid4()}")
    assert (await client.get("/api/calls")).json() == []
    assert (await client.get(f"/api/calls/{call}")).status_code == 404
    # Nor can one customer save into another's call.
    await _save_now(uuid4(), call, record)


async def test_conversations_go_with_the_agent_but_the_call_still_counts(client, agent_url, record, owner_db):  # noqa: F811
    _, _, organization, call = read(await client.post(f"{agent_url}/call"))
    await _save_now(organization, call, record)
    await client.delete(agent_url)
    assert await owner_db.fetchval("SELECT count(*) FROM conversations WHERE call_id = $1", call) == 0
    assert await owner_db.fetchval("SELECT count(*) FROM calls WHERE id = $1", call) == 1
    await _save_now(organization, call, record)  # the agent was deleted during the call
    assert (await client.get("/api/calls")).json() == []


async def test_conversations_are_hidden_and_then_deleted_after_30_days(client, agent_url, record, owner_db):  # noqa: F811
    calls = [read(await client.post(f"{agent_url}/call"))[2:] for _ in range(2)]
    for (organization, call), days in zip(calls, (31, 29)):
        # The app cannot save an old call, so a new one is made older.
        await _save_now(organization, call, record)
        await owner_db.execute(
            "UPDATE conversations SET started_at = now() - make_interval(days => $2) WHERE call_id = $1", call, days
        )
    assert [c["id"] for c in (await client.get("/api/calls")).json()] == [str(calls[1][1])]
    async with tenant(uuid4()) as connection:  # clears every customer's
        await connection.execute(text("SELECT forget_old_conversations()"))
    left = await owner_db.fetch("SELECT call_id FROM conversations WHERE call_id = ANY($1)", [c for _, c in calls])
    assert [row["call_id"] for row in left] == [calls[1][1]]


async def test_older_calls_come_in_pages(client, agent_url, owner_db):  # noqa: F811
    agent = agent_url.rsplit("/", 1)[1]
    await owner_db.execute(
        "WITH c AS (INSERT INTO calls (organization_id, agent_id) SELECT organization_id, id FROM agents, "
        "generate_series(1, 60) WHERE id = $1::uuid RETURNING id, organization_id, agent_id) "
        "INSERT INTO conversations (call_id, organization_id, agent_id, language, started_at, seconds, turns, agent_sound, caller_sound) "
        "SELECT id, organization_id, agent_id, 'en', now() - row_number() OVER () * interval '1 minute', 5, '[]', '{}', '{}' FROM c",
        agent,
    )
    first = (await client.get("/api/calls")).json()
    rest = (await client.get("/api/calls", params={"before": first[-1]["started_at"]})).json()
    assert (len(first), len(rest)) == (PAGE, 10) and len({c["id"] for c in first + rest}) == 60


async def test_signed_out_people_see_no_calls(client):
    assert (await client.get("/api/calls")).status_code == 401
