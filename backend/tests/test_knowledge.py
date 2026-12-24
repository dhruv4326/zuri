import asyncio
from uuid import uuid4

import pytest
from livekit.agents import llm

from app import knowledge
from app.auth import current_session
from app.call_agent import CallAgent
from app.call_record import CallRecord
from app.db import engine
from app.passages import OVERLAP, SIZE, split
from app.pdf import MAX_PAGES, PROBLEMS, Unreadable, read_pdf

from tests.test_agents import BAKERY

EGGLESS = {"question": "Do you have eggless cakes?", "answer": "Yes, 700 rupees for half a kilo."}
PARKING = {"question": "Is there parking?", "answer": "Yes, behind the shop, free for one hour."}
DELIVERY = {"question": "Do you deliver?", "answer": "Within 5 kilometres, for 50 rupees."}


def pdf(*pages: str) -> bytes:
    """A small but real PDF with one line of text on each page."""
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(len(pages)))
    objects = ["<</Type/Catalog/Pages 2 0 R>>", f"<</Type/Pages/Count {len(pages)}/Kids[{kids}]>>"]
    font = "<</Font<</F<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>"
    for i, line in enumerate(pages):
        objects.append(
            f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 600 800]/Resources{font}/Contents {4 + 2 * i} 0 R>>"
        )
        stream = f"BT /F 12 Tf 40 700 Td ({line}) Tj ET"
        objects.append(f"<</Length {len(stream)}>>stream\n{stream}\nendstream")
    content, offsets = "%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(content))
        content += f"{number} 0 obj\n{body}\nendobj\n"
    table = "".join(f"{offset:010} 00000 n \n" for offset in offsets)
    size = len(objects) + 1
    content += f"xref\n0 {size}\n0000000000 65535 f \n{table}trailer<</Size {size}/Root 1 0 R>>\n"
    return f"{content}startxref\n{content.index('xref')}\n%%EOF".encode()


@pytest.fixture
async def url(client, sign_in):
    await sign_in(f"knows-{uuid4()}")
    agent = (await client.post("/api/agents", json=BAKERY)).json()
    return f"/api/agents/{agent['id']}/knowledge"


async def test_add_change_and_remove(client, url, owner_db):
    added = await client.post(f"{url}/question", json=EGGLESS)
    assert added.status_code == 201
    question = added.json()
    assert (question["title"], question["answer"]) == tuple(EGGLESS.values())

    file = await client.post(f"{url}/pdf?name=Cake%20menu.pdf", content=pdf("Plum cake costs 900 rupees.", "Page two"))
    assert file.status_code == 201, file.text
    assert (file.json()["title"], file.json()["pages"]) == ("Cake menu.pdf", 2)
    assert (await client.get(url)).json() == [question, file.json()]

    changed = await client.put(f"{url}/question/{question['id']}", json=PARKING)
    assert changed.json()["title"] == PARKING["question"]
    passages = "SELECT content FROM passages WHERE source_id = $1"
    assert [r["content"] for r in await owner_db.fetch(passages, question["id"])] == ["\n".join(PARKING.values())]
    assert (await client.put(f"{url}/question/{file.json()['id']}", json=PARKING)).status_code == 404

    assert (await client.delete(f"{url}/{file.json()['id']}")).status_code == 204
    assert await owner_db.fetch(passages, file.json()["id"]) == []
    assert len((await client.get(url)).json()) == 1


async def test_another_customer_sees_and_changes_nothing(client, sign_in, url):
    await client.post(f"{url}/question", json=EGGLESS)
    source = (await client.get(url)).json()[0]["id"]
    cookies = dict(client.cookies)

    await sign_in("nosy")
    assert (await client.get(url)).json() == []
    assert (await client.post(f"{url}/question", json=PARKING)).status_code == 404
    assert (await client.post(f"{url}/pdf?name=x.pdf", content=pdf("x"))).status_code == 404
    assert (await client.put(f"{url}/question/{source}", json=PARKING)).status_code == 404
    await client.delete(f"{url}/{source}")

    client.cookies.clear()
    assert (await client.get(url)).status_code == 401
    client.cookies.update(cookies)
    assert [s["title"] for s in (await client.get(url)).json()] == [EGGLESS["question"]]


async def test_limits(client, url, monkeypatch):
    monkeypatch.setattr(knowledge, "MAX_SOURCES", 3)
    answers = await asyncio.gather(*(client.post(f"{url}/question", json=EGGLESS) for _ in range(6)))
    assert sorted(a.status_code for a in answers) == [201] * 3 + [409] * 3
    monkeypatch.setattr(knowledge, "MAX_SOURCES", 50)
    monkeypatch.setattr(knowledge, "MAX_PASSAGES", 3)
    assert (await client.post(f"{url}/pdf?name=x.pdf", content=pdf("One more"))).status_code == 409
    too_big = await client.post(f"{url}/pdf?name=x.pdf", content=b"x" * (knowledge.MAX_PDF_BYTES + 1))
    assert too_big.status_code == 409  # refused before it was even received
    monkeypatch.setattr(knowledge, "MAX_PASSAGES", 2000)
    too_big = await client.post(f"{url}/pdf?name=x.pdf", content=b"x" * (knowledge.MAX_PDF_BYTES + 1))
    assert too_big.status_code == 413
    assert (await client.post(f"{url}/question", json={**EGGLESS, "answer": " "})).status_code == 422


async def test_files_that_cannot_be_used(client, url):
    cases = {
        "broken": b"not a pdf",
        "empty": pdf(""),
        "long": pdf(*["x"] * (MAX_PAGES + 1)),
    }
    for problem, content in cases.items():
        answer = await client.post(f"{url}/pdf?name=x.pdf", content=content)
        assert (answer.status_code, answer.json()["detail"]) == (422, PROBLEMS[problem])
    assert (await client.get(url)).json() == []


def test_a_pdf_that_never_finishes_is_stopped(monkeypatch):
    monkeypatch.setattr("app.pdf.SECONDS", 0.01)
    with pytest.raises(Unreadable):
        read_pdf(pdf("x"))


def test_split():
    assert split("  \n ") == []
    assert split("One\r\n\r\n two\0 \x07") == ["One\n\ntwo"]
    sentences = " ".join(f"Sentence number {i} is here." for i in range(200))
    passages = split(sentences)
    assert all(0 < len(p) <= SIZE for p in passages) and all(p.endswith(".") for p in passages)
    assert all(before[-20:] in after[: OVERLAP + 20] for before, after in zip(passages, passages[1:]))
    assert all(f"Sentence number {i} is here." in " ".join(passages) for i in range(200))
    assert "".join(split("x" * 2000)) == "x" * 2000  # nowhere to break


async def ask(client, url, *said: str) -> str:
    """What the language model would receive as the caller's last message."""
    session = await current_session(client)  # it only needs the cookies
    agent = CallAgent("", session.organization_id, url.split("/")[3], engine, has_knowledge=True, record=CallRecord())
    context = llm.ChatContext.empty()
    for words in said:
        context.add_message(role="user", content=words)
    await agent._add_knowledge(context)
    assert [m.text_content for m in context.items[:-1]] == list(said[:-1])
    return context.items[-1].text_content


async def test_the_agent_finds_the_right_passage(client, url):
    for entry in (PARKING, EGGLESS, DELIVERY):
        await client.post(f"{url}/question", json=entry)
    await client.post(f"{url}/pdf?name=Allergies.pdf", content=pdf("Our kitchen uses nuts, milk and wheat."))

    for words, expected in {
        "how much is a cake without egg": "700 rupees",
        "क्या आप घर पर डिलीवरी करते हैं": "5 kilometres",
        "where can I leave my car": "behind the shop",
    }.items():
        message = await ask(client, url, words)
        assert message.endswith(f"The caller says: {words}")
        assert expected in message.split("</passage>")[0]
    assert 'from="Allergies.pdf"' in await ask(client, url, "I am allergic to nuts")
    follow_up = await ask(client, url, "do you have eggless cakes", "and how much for half a kilo?")
    assert "700 rupees" in follow_up.split("</passage>")[0]


async def test_a_failed_search_does_not_stop_the_call(client, url, monkeypatch):
    async def fail(*_):
        raise OSError

    monkeypatch.setattr("app.call_agent.find", fail)
    assert await ask(client, url, "hello") == "hello"
