# Zuri

Build a voice agent without code, talk to it in the browser, and add it to a website.

**Status:** in development. You can sign in, create agents and call them from the browser. Adding them to a website is next.

## How it is built

- `frontend/`: React and TypeScript, served by Caddy
- `backend/`: FastAPI and Postgres (with pgvector)
- `backend/app/worker.py`: the voice agent, using LiveKit for the call, Smallest AI or Sarvam for speech and Claude for the answers

### Keeping customers apart

Every customer table has row-level security. The API connects to Postgres with a login that cannot bypass it, and
names the current customer at the start of each transaction (`backend/app/db.py`). A query that forgets to filter
returns nothing from other customers. `backend/tests/test_separation.py` proves it against a real database, and fails
if a new table is added without protection.

Session tokens are stored only as hashes, in a table the API's login cannot read directly.

### Calls

The browser asks the API for a call. Postgres checks the daily limits and records the call in one step, so many requests
at once cannot pass a limit. The API returns a signed pass for one LiveKit room, and the voice agent answers each pass
only once. Every call runs in its own process and ends after five minutes.

## Run it locally

Needs Docker, Python 3.11 or later, and Node 22 or later.

1. Copy `.env.example` to `.env` and fill in the passwords and secret. Set `DEV_SIGN_IN=true` to skip Google.
2. Database: `docker compose --env-file .env -f docker-compose.dev.yml up -d`
3. Backend, in `backend/`: create a virtual environment, `pip install -r requirements-dev.txt`,
   `python -m app.migrate`, then `python -m uvicorn app.main:app --port 8020`
4. Voice agent, in `backend/`: add the LiveKit, speech and Claude keys to `.env`, then `python -m app.worker dev`
5. Site, in `frontend/`: `npm install`, then `npm run dev`, and open http://localhost:5174

Tests, in `backend/`: `python -m pytest`. They use a separate `zuri_test` database.

## Google sign-in

In Google Cloud Console, create an OAuth client of type "Web application" with these redirect addresses, then put its
ID and secret in `.env`:

- `http://localhost:5174/api/auth/google/callback`
- `https://YOUR-DOMAIN/api/auth/google/callback`
