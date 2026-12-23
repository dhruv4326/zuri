# Zuri

Build a voice agent without code, talk to it in the browser, and add it to a website.

**Status:** in development. You can sign in, and create and edit agents. Talking to them is next.

## How it is built

- `frontend/`: React and TypeScript, served by Caddy
- `backend/`: FastAPI and Postgres (with pgvector)

### Keeping customers apart

Every customer table has row-level security. The API connects to Postgres with a login that cannot bypass it, and
names the current customer at the start of each transaction (`backend/app/db.py`). A query that forgets to filter
returns nothing from other customers. `backend/tests/test_separation.py` proves it against a real database, and fails
if a new table is added without protection.

Session tokens are stored only as hashes, in a table the API's login cannot read directly.

## Run it locally

Needs Docker, Python 3.11 or later, and Node 22 or later.

1. Copy `.env.example` to `.env` and fill in the passwords and secret. Set `DEV_SIGN_IN=true` to skip Google.
2. Database: `docker compose --env-file .env -f docker-compose.dev.yml up -d`
3. Backend, in `backend/`: create a virtual environment, `pip install -r requirements-dev.txt`,
   `python -m app.migrate`, then `python -m uvicorn app.main:app --port 8020`
4. Site, in `frontend/`: `npm install`, then `npm run dev`, and open http://localhost:5174

Tests, in `backend/`: `python -m pytest`. They use a separate `zuri_test` database.

## Google sign-in

In Google Cloud Console, create an OAuth client of type "Web application" with these redirect addresses, then put its
ID and secret in `.env`:

- `http://localhost:5174/api/auth/google/callback`
- `https://YOUR-DOMAIN/api/auth/google/callback`
