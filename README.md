# AgentForge

Multi-tenant, self-hostable platform for building and running AI agents.

**Status: early development.** The backend for identity, tenancy, agents and single-message runs works. Tools, RAG, API keys, evaluations and the web UI are not built yet.

## Run it (Python 3.11+)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs for the interactive API. SQLite is used by default; set `DATABASE_URL` (`postgresql+psycopg://user:password@host/db`) to use PostgreSQL.

With Docker: `docker compose up --build` (the Compose setup has not been run yet).

## Deploy free (works from a phone)

1. At neon.com create a project and copy its connection string.
2. At render.com choose New, then Blueprint, and pick this repository.
3. Paste the connection string as `DATABASE_URL`. `ENCRYPTION_KEY` is generated for you.
4. Open `https://<your-service>.onrender.com/docs`.

The free service sleeps after 15 idle minutes and takes about a minute to wake. This deployment has not been tried yet, and there is no rate limiting, so treat it as a demo.

## Try an agent (in /docs)

1. Register, then log in. Press **Authorize** and paste the token.
2. Create an organization and keep its `id`.
3. `PUT .../providers/groq` with your API key (or `xai`, `openai`, `anthropic`).
4. Create an agent with `model` set to `groq:openai/gpt-oss-120b`.
5. Publish it, then call `.../run` with a message.

Running locally, set `ENCRYPTION_KEY` to any random string of 32 or more characters.

## Test

```bash
cd backend && python -m pytest
```

Set `TEST_DATABASE_URL` to run against PostgreSQL. **The tests wipe that database.**

## What works

- Register, log in, log out (scrypt password hashes, hashed session tokens)
- Organizations with owner, admin, developer and viewer roles
- Single-use invitations bound to an email address
- Tenant isolation and an audit log
- Runs with Groq, xAI Grok, OpenAI and Claude, using each organization's own encrypted key
- Run history with status, tokens and latency
- Agents: create, edit, publish numbered versions, archive (API only)

## Roadmap

1. Finish foundation: pgvector, CI, verify Compose
2. Finish identity: password reset, email verification, rate limiting, web UI
3. Web UI, streaming and conversations, tools and MCP, RAG, publishing, evaluations, hardening
