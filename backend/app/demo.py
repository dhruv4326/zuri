"""The demo: a workspace of one's own for a day, with sample agents and past calls, and no sign-in."""

import asyncio
import json
import math
import secrets
from datetime import timedelta
from functools import lru_cache
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import text

from .auth import hash_token, set_session_cookie
from .db import tenant
from .embeddings import embed_passages
from .websites import visitor_id

router = APIRouter(prefix="/api/demo")

HOURS = 24
PER_VISITOR = 10  # a day. People in one office share an address.
PER_DAY = 200

BAKERY = {
    "name": "Rosewood Bakery",
    "language": "en",
    "voice": "priya",
    "greeting": "Hello, Rosewood Bakery. How can I help?",
    "instructions": """You answer calls for Rosewood Bakery on MG Road in Pune, next to the post office.

Opening hours: 9 am to 8 pm. On Sunday we close at 2 pm.
We sell cakes, breads, cookies and coffee.

Cakes start at 600 rupees for half a kilo and need one day's notice.
Eggless cakes cost 100 rupees more.
Delivery is 50 rupees within 5 kilometres. We don't deliver further than that.

If someone wants to order, tell them to visit the shop.
If you don't know something, say so.""",
    "websites": ["rosewoodbakery.example"],
    "button_color": "#7a2038",
}
CLINIC = {
    "name": "City Dental Clinic",
    "language": "hi",
    "voice": "shubh",
    "greeting": "नमस्ते, सिटी डेंटल क्लिनिक। मैं आपकी क्या मदद कर सकता हूँ?",
    "instructions": """You answer calls for City Dental Clinic in Indore.

Open Monday to Saturday, 10 am to 7 pm. Closed on Sunday.
A check-up costs 300 rupees. Teeth cleaning starts at 800 rupees and takes about 40 minutes.

You are not a dentist, so don't give medical advice. For strong pain, bleeding or swelling, tell them to see a
dentist today.
To book, tell them to visit the clinic.""",
    "websites": ["citydental.example"],
    "button_color": "#1f3a6e",
}
KNOWLEDGE = [
    ("Do you make wedding cakes?", "Yes, with two weeks' notice. Prices start at 4,000 rupees for two tiers."),
    ("Which cakes are free of nuts?", "Vanilla, chocolate and pineapple. We use nuts in the same kitchen."),
    ("Can I pay by UPI?", "Yes. We take UPI, cards and cash."),
]

# How long ago, which agent, from which website, and what was said. The agent speaks first.
CALLS = [
    (
        timedelta(hours=26), BAKERY, True,
        [
            "Hello, Rosewood Bakery. How can I help?",
            "Do you have eggless cakes?",
            "Yes. They start at 700 rupees for half a kilo, and we need one day's notice.",
            "Can you deliver tomorrow evening?",
            "Yes, within 5 kilometres of the shop, for 50 rupees. Please visit the shop to order.",
            "Great, and how late are you open?",
            "We're open until 8 in the evening, and until 2 on Sundays.",
            "Perfect, thank you.",
            "You're welcome. Have a lovely day.",
        ],
    ),
    (
        timedelta(hours=29), CLINIC, True,
        [
            CLINIC["greeting"],
            "दाँत की सफ़ाई का कितना लगता है?",
            "दाँतों की सफ़ाई 800 रुपये से शुरू होती है और लगभग 40 मिनट लगते हैं।",
            "रविवार को खुला है?",
            "रविवार को क्लिनिक बंद रहता है। सोमवार से शनिवार, सुबह 10 से शाम 7 बजे तक खुला है।",
        ],
    ),
    (
        timedelta(days=3), BAKERY, False,
        [
            "Hello, Rosewood Bakery. How can I help?",
            "Do you make wedding cakes?",
            "Yes, with two weeks' notice. A two-tier cake starts at 4,000 rupees.",
        ],
    ),
]


def _noise(n: float) -> float:
    return abs(math.sin(n * 127.1) * 43758.5453) % 1


def sample_conversation(lines: list[str]) -> dict:
    """The times and loudness a real call would have, at the usual speed of speech."""
    turns, waits, now = [], [], 0.2
    for i, line in enumerate(lines):
        who = "caller" if i % 2 else "agent"
        if i:
            pause = 0.8 if who == "caller" else 1.9 + _noise(i + len(line)) * 0.7
            now += pause
            if who == "agent":
                waits.append(pause)
        end = now + max(1.1, len(line) * 0.066)
        turns.append({"who": who, "text": line, "from": round(now, 2), "to": round(end, 2)})
        now = end
    seconds = now + 0.6
    sound = {"agent": [0] * int(seconds * 10), "caller": [0] * int(seconds * 10)}
    for turn in turns:
        for tenth in range(int(turn["from"] * 10), int(turn["to"] * 10)):
            wave = 0.25 + 0.6 * abs(math.sin(tenth * 0.43 + turn["from"]))
            sound[turn["who"]][tenth] = int(100 * wave * (0.45 + 0.55 * _noise(tenth)))
    return {
        "seconds": seconds,
        "reply_seconds": sorted(waits)[len(waits) // 2],
        "cost": round(seconds * 0.00025, 6),
        "turns": json.dumps(turns),
        "agent_sound": sound["agent"],
        "caller_sound": sound["caller"],
    }


@lru_cache(maxsize=1)
def _knowledge() -> list[tuple[str, str, str, str]]:
    passages = [f"{question}\n{answer}" for question, answer in KNOWLEDGE]
    return [
        (*entry, passage, str(vector))
        for entry, passage, vector in zip(KNOWLEDGE, passages, embed_passages(passages), strict=True)
    ]


async def _fill(connection) -> None:
    agents = {}
    for agent in (CLINIC, BAKERY):  # the newest is listed first
        row = await connection.execute(
            text(
                f"INSERT INTO agents ({', '.join(agent)}, created_at) VALUES (:{', :'.join(agent)}, clock_timestamp()) "
                "RETURNING id"
            ),
            agent,
        )
        agents[agent["name"]] = row.scalar_one()
    for question, answer, passage, vector in _knowledge():
        await connection.execute(
            text(
                "WITH source AS (INSERT INTO sources (agent_id, title, answer, created_at) "
                "VALUES (:agent, :title, :answer, clock_timestamp()) RETURNING id) "
                "INSERT INTO passages (agent_id, source_id, content, embedding) "
                "SELECT :agent, id, :content, CAST(CAST(:vector AS text) AS vector) FROM source"
            ),
            {
                "agent": agents[BAKERY["name"]],
                "title": question,
                "answer": answer,
                "content": passage,
                "vector": vector,
            },
        )
    for age, agent, on_website, lines in CALLS:
        website = agent["websites"][0] if on_website else None
        call = await connection.execute(
            text("SELECT add_sample_call(:agent, :website, :age)"),
            {"agent": agents[agent["name"]], "website": website, "age": age},
        )
        await connection.execute(
            text(
                "INSERT INTO conversations (call_id, agent_id, language, started_at, seconds, reply_seconds, cost, "
                "turns, agent_sound, caller_sound) VALUES (:call, :agent, :language, now() - CAST(:age AS interval), "
                ":seconds, :reply_seconds, CAST(CAST(:cost AS float8) AS numeric), CAST(:turns AS jsonb), "
                ":agent_sound, :caller_sound)"
            ),
            {
                "call": call.scalar_one(),
                "agent": agents[agent["name"]],
                "language": agent["language"],
                "age": age,
                **sample_conversation(lines),
            },
        )


@router.post("", status_code=204)
async def start(request: Request, response: Response):
    token, organization = secrets.token_urlsafe(32), uuid4()
    await asyncio.to_thread(_knowledge)  # slow the first time, so not while others wait for the database
    async with tenant(organization) as connection:
        started = await connection.execute(
            text("SELECT start_demo(:organization, :visitor, :hash, :hours, :per_visitor, :per_day)"),
            {
                "organization": organization,
                "visitor": visitor_id(request),
                "hash": hash_token(token),
                "hours": HOURS,
                "per_visitor": PER_VISITOR,
                "per_day": PER_DAY,
            },
        )
        if not started.scalar_one():
            raise HTTPException(429, "The demo has been opened too many times today. Try again tomorrow.")
        await _fill(connection)
    set_session_cookie(response, token, HOURS * 3600)
