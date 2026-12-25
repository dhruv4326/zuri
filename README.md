# Zuri

Build a voice agent without code, talk to it in the browser, and add it to a website.

**Status:** in development. You can sign in, create agents, teach them from PDFs and questions with answers, call them,
put them on a website, and read past calls with their speed and cost. Anyone can try the demo without an account.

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

### Call history

During a call, the voice agent notes what each side said and when, and how loud they were ten times a second
(`backend/app/call_record.py`). It saves this when the call ends. That is enough to draw the call and replay it silently.

- **No sound is kept**, by us or by LiveKit. The written conversation is deleted after 30 days, or with its agent. The call
  window tells visitors that the business can read the call.
- **Reply time** runs from the caller's last word to the agent's first, so it includes the second of silence that ends a
  caller's turn. The history shows the median.
- **Cost** is worked out from the services' own usage counts and the prices in `backend/app/cost.py`. Update them when a
  price or model changes. LiveKit's minutes are not included.

### The demo

"Try the demo" gives each visitor a customer account of their own with made-up agents and past calls
(`backend/app/demo.py`), so visitors never see each other's changes and nothing is shared with real customers.

- **Calls:** 3 a day for each visitor, however many demos they open, 15 a day for all demos together, and 2 minutes each.
  Change these in `.env`.
- **Left out:** PDFs, and the button on real websites.
- **Deleted:** it stops working after a day and is deleted after two, together with the keyed hash of the visitor's
  network address that the limits need.

### Knowledge

PDFs and questions with answers are cut into short passages, and each is stored with a vector that stands for its meaning
(pgvector). During a call, the caller's words are turned into a vector too, and the eight closest passages go to the
language model with that one question. A question in Hindi finds an answer written in English.

- The search model runs on our own processor (`backend/app/embeddings.py`), so it is free and customers' documents are
  not sent anywhere to be indexed. Only the passages found for a question reach the language model.
- A PDF is read by a separate program with a time limit and none of our keys, so a harmful file cannot stop the website.
- Scanned PDFs have no text to read. The page says so.

### The button on a website

`frontend/public/widget.js` is the one line customers add to their site. It draws the button and opens the call window
(`frontend/src/Embed.tsx`) in a frame, so neither side can read the other's page or cookies.

- **Allowed websites:** the button asks the API whether it may show, and the call window finds out from the browser which
  site it is on. This stops other websites from using an agent. A program that is not a browser can claim to be any
  site, so the limits below apply to every call.
- **Limits:** each visitor per hour, each agent per day, each customer per day, and all of Zuri per day. Visitors are
  counted by a keyed hash of their network address, which is cleared after an hour, the next time someone calls.

To try it, open `sample-site/index.html` as described at the top of that file.

## Run it locally

Needs Docker, Python 3.11 or later, and Node 22 or later.

1. Copy `.env.example` to `.env` and fill in the passwords and secret. Set `DEV_SIGN_IN=true` to skip Google.
2. Database: `docker compose --env-file .env -f docker-compose.dev.yml up -d`
3. Backend, in `backend/`: create a virtual environment, `pip install -r requirements-dev.txt`,
   `python -m app.embeddings` (downloads the search model once, 135 MB), `python -m app.migrate`, then
   `python -m uvicorn app.main:app --port 8020`
4. Voice agent, in `backend/`: add the LiveKit, speech and Claude keys to `.env`, then `python -m app.worker dev`
5. Site, in `frontend/`: `npm install`, then `npm run dev`, and open http://localhost:5174

Tests, in `backend/`: `python -m pytest`. They use a separate `zuri_test` database.

## Google sign-in

In Google Cloud Console, create an OAuth client of type "Web application" with these redirect addresses, then put its
ID and secret in `.env`:

- `http://localhost:5174/api/auth/google/callback`
- `https://YOUR-DOMAIN/api/auth/google/callback`
