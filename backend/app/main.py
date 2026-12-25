import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.middleware.sessions import SessionMiddleware

from . import agents, auth, calls, demo, history, knowledge, websites
from .config import settings
from .db import engine, tenant

log = logging.getLogger("zuri")


async def forget_old() -> None:
    while True:
        try:
            async with engine.begin() as connection:
                await connection.execute(text("SELECT forget_old_conversations(), forget_old_demos()"))
        except Exception:
            log.exception("Could not clear old conversations and demos")
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(_: FastAPI):
    forgetting = asyncio.create_task(forget_old())
    yield
    forgetting.cancel()


app = FastAPI(title="Zuri", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

# Remembers which sign-in attempt this browser started. Not used once the person is signed in.
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,
    session_cookie="zuri_signin",
    max_age=600,
    same_site="lax",
    https_only=settings.secure,
)


@app.middleware("http")
async def only_from_our_pages(request: Request, call_next):
    """Another website must not be able to change things using a signed-in person's cookie."""
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("origin") != settings.public_url:
        return JSONResponse({"detail": "This request did not come from Zuri."}, 403)
    return await call_next(request)


app.include_router(auth.router)
app.include_router(agents.router)
app.include_router(calls.router)
app.include_router(demo.router)
app.include_router(history.router)
app.include_router(knowledge.router)
app.include_router(websites.router)


@app.get("/api/health")
async def health():
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/api/me")
async def me(session: auth.CurrentSession):
    async with tenant(session.organization_id) as connection:
        row = (
            await connection.execute(
                text(
                    "SELECT u.name, u.email, u.picture_url, o.name AS organization, (SELECT count(*) FROM calls "
                    "WHERE created_at >= date_trunc('day', now(), 'UTC')) AS calls_today "
                    "FROM users u JOIN organizations o ON o.id = u.organization_id WHERE u.id = :id"
                ),
                {"id": session.user_id},
            )
        ).one()
    calls_per_day = settings.demo_calls_per_visitor if session.demo else settings.max_calls_per_day
    return {**row._mapping, "calls_per_day": calls_per_day, "demo": session.demo}
