import asyncio

import pytest
from authlib.integrations.base_client import OAuthError
from pydantic import ValidationError

from app.config import Settings

CALLBACK = "/api/auth/google/callback"
ASHA = {"sub": "g-asha", "email": "asha@example.com", "name": "Asha"}


async def test_signed_out_people_get_nothing(client):
    assert (await client.get("/api/me")).status_code == 401
    client.cookies.set("zuri", "made-up")
    assert (await client.get("/api/me")).status_code == 401


async def test_google_sign_in_and_out(client, google, owner_db):
    google(ASHA)
    response = await client.get(CALLBACK)
    assert response.status_code == 303
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie

    me = (await client.get("/api/me")).json()
    assert (me["email"], me["organization"]) == ("asha@example.com", "Asha's workspace")

    token = client.cookies["zuri"]
    assert not await owner_db.fetchval("SELECT count(*) FROM sessions WHERE token_hash = $1", token.encode())

    # The old cookie must stop working, not just disappear from the browser.
    assert (await client.post("/api/auth/sign-out")).status_code == 204
    client.cookies.set("zuri", token)
    assert (await client.get("/api/me")).status_code == 401


async def test_returning_person_keeps_their_workspace(client, google, owner_db):
    person = {"sub": "g-ravi", "email": "old@example.com", "name": "Ravi"}
    google(person)
    await asyncio.gather(*(client.get(CALLBACK) for _ in range(5)))
    google({**person, "email": "new@example.com"})
    await client.get(CALLBACK)
    assert (await client.get("/api/me")).json()["email"] == "new@example.com"
    rows = await owner_db.fetch("SELECT 1 FROM organizations WHERE name = $1", "Ravi's workspace")
    assert len(rows) == 1


async def test_expired_session(client, google, owner_db):
    google({"sub": "g-old", "email": "o@example.com", "name": "Old"})
    await client.get(CALLBACK)
    await owner_db.execute(
        "UPDATE sessions SET expires_at = now() - interval '1 second' "
        "WHERE user_id = (SELECT id FROM users WHERE google_subject = 'g-old')"
    )
    assert (await client.get("/api/me")).status_code == 401


@pytest.mark.parametrize(
    "answer, goes_to",
    [
        (OAuthError(error="mismatching_state"), "/?signin=failed"),
        (OAuthError(error="access_denied"), ""),
        (RuntimeError("network"), "/?signin=failed"),
        ({**ASHA, "email_verified": False}, "/?signin=failed"),
    ],
)
async def test_failed_google_sign_in(client, google, answer, goes_to):
    google(answer)
    response = await client.get(CALLBACK)
    assert response.headers["location"] == "http://localhost:5174" + goes_to
    assert "zuri" not in response.cookies


async def test_forged_callback_is_refused(client):
    response = await client.get(CALLBACK + "?code=x&state=forged")
    assert response.headers["location"].endswith("signin=failed")


async def test_other_websites_cannot_make_changes(client):
    for origin in ("https://evil.example", "null", ""):
        assert (await client.post("/api/auth/dev", headers={"Origin": origin})).status_code == 403


def test_dev_sign_in_is_refused_on_a_real_address():
    with pytest.raises(ValidationError):
        Settings(public_url="https://zuri.example.com", dev_sign_in=True)
