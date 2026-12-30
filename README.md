# AgentForge

Multi-tenant, self-hostable platform for building and running AI agents.

**Status: early development.** The backend for identity, tenancy and agent management works. The runtime, tools, RAG, API keys, evaluations and the web UI are not built yet.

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
- Agents: create, edit, publish numbered versions, archive (API only)

## Roadmap

1. Finish foundation: pgvector, CI, verify Compose
2. Finish identity: password reset, email verification, rate limiting, web UI
3. Agent web UI, runtime, tools and MCP, RAG, publishing, evaluations, hardening
