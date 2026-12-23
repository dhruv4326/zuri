"""Tests use a real Postgres, in a database of their own that is rebuilt on every run."""

import asyncio
import os

os.environ.update(
    DB_NAME="zuri_test",
    PUBLIC_URL="http://localhost:5174",
    DEV_SIGN_IN="true",
    GOOGLE_CLIENT_ID="test-client",
    GOOGLE_CLIENT_SECRET="test-secret",
    LIVEKIT_URL="wss://test.livekit.cloud",
    LIVEKIT_API_KEY="test-key",
    LIVEKIT_API_SECRET="test-secret-test-secret-test-secret",
)

import asyncpg
import httpx
import pytest

from app import db, migrate
from app.config import settings
from app.main import app

ORIGIN = {"Origin": settings.public_url}


async def owner(database: str) -> asyncpg.Connection:
    return await asyncpg.connect(
        host=settings.db_host,
        port=settings.db_port,
        user="zuri_owner",
        password=settings.db_owner_password,
        database=database,
    )


async def _rebuild() -> None:
    connection = await owner("postgres")
    await connection.execute("DROP DATABASE IF EXISTS zuri_test WITH (FORCE)")
    await connection.execute("CREATE DATABASE zuri_test")
    await connection.close()


@pytest.fixture(scope="session", autouse=True)
def database():
    asyncio.run(_rebuild())
    migrate.main()


@pytest.fixture(scope="session", autouse=True)
async def close_pool(database):
    yield
    await db.engine.dispose()


@pytest.fixture
async def owner_db():
    connection = await owner("zuri_test")
    yield connection
    await connection.close()


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url=settings.public_url, headers=ORIGIN) as c:
        yield c


@pytest.fixture
def google(monkeypatch):
    """Makes Google answer with the given person, or raise the given error."""

    def answer(result):
        async def authorize_access_token(_request):
            if isinstance(result, Exception):
                raise result
            return {"userinfo": {"email_verified": True, **result}}

        monkeypatch.setattr("app.auth.oauth.google.authorize_access_token", authorize_access_token)

    return answer


@pytest.fixture
def sign_in(client, google):
    async def as_person(name: str):
        google({"sub": f"g-{name}", "email": f"{name}@example.com", "name": name})
        await client.get("/api/auth/google/callback")

    return as_person
