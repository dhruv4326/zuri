from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.middleware.sessions import SessionMiddleware

from . import agents, auth, calls, knowledge, websites
from .config import settings
from .db import engine, tenant

app = FastAPI(title="Zuri", docs_url=None, redoc_url=None, openapi_url=None)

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
    return {**row._mapping, "calls_per_day": settings.max_calls_per_day}
