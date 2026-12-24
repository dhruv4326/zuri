"""The call button on customers' websites. Visitors use these addresses without signing in."""

import hashlib
import hmac
import re
from ipaddress import ip_address, ip_network
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import AfterValidator, BaseModel
from sqlalchemy import text

from .calls import CallsReady, call_pass
from .config import settings
from .db import engine

router = APIRouter(prefix="/api/website")

SITE = re.compile(r"(localhost|([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9])(:\d{1,5})?")

PROBLEMS = {
    "en": {
        "not_allowed": (403, "Calls are not available on this website."),
        "visitor_limit": (429, "You have made several calls in the last hour. Please try again later."),
        "day_limit": (429, "All of today's calls have been used. Please try again tomorrow."),
    },
    "hi": {
        "not_allowed": (403, "इस वेबसाइट पर कॉल की सुविधा नहीं है।"),
        "visitor_limit": (429, "पिछले एक घंटे में आपने कई कॉल की हैं। कृपया थोड़ी देर बाद कोशिश करें।"),
        "day_limit": (429, "आज की सभी कॉल पूरी हो गई हैं। कृपया कल कोशिश करें।"),
    },
}


def clean_site(value: str) -> str:
    """'https://www.Example.com/shop' becomes 'example.com', so a site matches with or without www."""
    value = value.strip().lower()
    try:
        site = urlsplit(value if "://" in value else f"https://{value}").netloc.encode("idna").decode()
    except UnicodeError:
        site = ""
    site = site.removeprefix("www.")
    if len(site) > 253 or not SITE.fullmatch(site):
        raise ValueError("Enter a website address such as example.com")
    return site


Site = Annotated[str, AfterValidator(clean_site)]


def visitor_id(request: Request) -> bytes:
    # Our Caddy sets this header and replaces any value the visitor sent. Without Caddy, it is the direct address.
    address = ip_address(request.headers.get("x-client-ip") or request.client.host)
    if address.version == 6:
        address = ip_network((address, 64), strict=False).network_address  # one home has many IPv6 addresses
    return hmac.digest(settings.session_secret.encode(), address.packed, hashlib.sha256)


async def _agent(agent_id: UUID):
    async with engine.connect() as connection:
        return (
            await connection.execute(text("SELECT * FROM website_agent(:id)"), {"id": agent_id})
        ).one_or_none()


@router.get("/{agent_id}")
async def button(agent_id: UUID, request: Request, response: Response, site: str = ""):
    """What the button and its call window show, for an allowed website only.

    The button asks from the customer's page, where the browser names the site in Origin. The call window asks from
    our own page, and says which site it was opened on.
    """
    origin = request.headers.get("origin", "")
    try:
        site = clean_site(origin if origin and origin != settings.public_url else site)
    except ValueError:
        site = ""
    agent = await _agent(agent_id)
    if agent is None or site not in agent.websites:
        raise HTTPException(403, "Add this website to the agent's allowed websites in Zuri.")
    if origin:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
    return {
        "name": agent.name,
        "language": agent.language,
        "greeting": agent.greeting,
        "button_color": agent.button_color,
    }


class WebsiteCall(BaseModel):
    site: Site


@router.post("/{agent_id}/call", dependencies=[CallsReady])
async def start_website_call(agent_id: UUID, call: WebsiteCall, request: Request):
    agent = await _agent(agent_id)
    async with engine.begin() as connection:
        started = (
            await connection.execute(
                text("SELECT * FROM start_website_call(:agent, :site, :visitor, :customer, :platform)"),
                {
                    "agent": agent_id,
                    "site": call.site,
                    "visitor": visitor_id(request),
                    "customer": settings.max_calls_per_day,
                    "platform": settings.max_calls_per_day_total,
                },
            )
        ).one()
    if started.problem:
        raise HTTPException(*PROBLEMS[agent.language if agent else "en"][started.problem])
    return call_pass(started.call_id, started.organization)
