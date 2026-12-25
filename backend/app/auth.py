"""Sign-in with Google, and the session cookie that keeps a person signed in."""

import hashlib
import logging
import secrets
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from authlib.integrations.base_client import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from httpx import HTTPError
from sqlalchemy import text

from .config import settings
from .db import engine

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth")

SESSION_DAYS = 14
# Browsers accept a __Host- cookie only over HTTPS and only from this exact host.
COOKIE = "__Host-zuri" if settings.secure else "zuri"

oauth = OAuth()
oauth.register(
    "google",
    client_id=settings.google_client_id,
    client_secret=settings.google_client_secret,
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
)


@dataclass(frozen=True)
class Session:
    user_id: UUID
    organization_id: UUID
    demo: bool


def hash_token(token: str) -> bytes:
    # Only the hash is stored, so a leaked database does not contain working sessions.
    return hashlib.sha256(token.encode()).digest()


async def current_session(request: Request) -> Session:
    if token := request.cookies.get(COOKIE):
        async with engine.begin() as connection:
            row = (
                await connection.execute(text("SELECT * FROM auth_session(:hash)"), {"hash": hash_token(token)})
            ).one_or_none()
        if row:
            return Session(row.user_id, row.organization_id, row.demo)
    raise HTTPException(401, "Sign in to continue.")


CurrentSession = Annotated[Session, Depends(current_session)]


def set_session_cookie(response: Response, token: str, seconds: int) -> None:
    response.set_cookie(
        COOKIE, token, max_age=seconds, path="/", secure=settings.secure, httponly=True, samesite="lax"
    )


async def _start_session(response: Response, subject: str, email: str, name: str, picture: str | None) -> None:
    token = secrets.token_urlsafe(32)
    async with engine.begin() as connection:
        await connection.execute(
            text("SELECT auth_sign_in(:subject, :email, :name, :picture, :hash, :days)"),
            {
                "subject": subject,
                "email": email,
                "name": name,
                "picture": picture,
                "hash": hash_token(token),
                "days": SESSION_DAYS,
            },
        )
    set_session_cookie(response, token, SESSION_DAYS * 86400)


@router.get("/options")
async def options():
    return {"google": bool(settings.google_client_id and settings.google_client_secret), "dev": settings.dev_sign_in}


@router.get("/google")
async def google(request: Request):
    if not settings.google_client_id:
        raise HTTPException(404, "Google sign-in is not set up.")
    try:
        return await oauth.google.authorize_redirect(request, f"{settings.public_url}/api/auth/google/callback")
    except HTTPError:
        log.exception("Could not reach Google")
        return RedirectResponse(f"{settings.public_url}/?signin=failed", 303)


@router.get("/google/callback")
async def google_callback(request: Request):
    failed = RedirectResponse(f"{settings.public_url}/?signin=failed", 303)
    try:
        # Checks the state, the code, and the signature, audience and nonce of Google's answer.
        person = (await oauth.google.authorize_access_token(request))["userinfo"]
    except OAuthError as error:
        cancelled = error.error == "access_denied"
        if not cancelled:
            log.warning("Google sign-in failed: %s", error.error)
        return RedirectResponse(settings.public_url, 303) if cancelled else failed
    except Exception:
        log.exception("Google sign-in failed")
        return failed
    if not person.get("email_verified"):
        return failed
    response = RedirectResponse(settings.public_url, 303)
    await _start_session(
        response, person["sub"], person["email"], person.get("name") or person["email"], person.get("picture")
    )
    return response


@router.post("/dev", status_code=204)
async def dev(response: Response):
    if not settings.dev_sign_in:
        raise HTTPException(404, "Not found.")
    await _start_session(response, "dev", "dev@example.com", "Dev User", None)


@router.post("/sign-out", status_code=204)
async def sign_out(request: Request, response: Response):
    if token := request.cookies.get(COOKIE):
        async with engine.begin() as connection:
            await connection.execute(text("SELECT auth_sign_out(:hash)"), {"hash": hash_token(token)})
    response.delete_cookie(COOKIE, path="/", secure=settings.secure, httponly=True, samesite="lax")
