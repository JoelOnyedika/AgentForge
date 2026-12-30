# AgentForge

Multi-tenant, self-hostable platform for building and running AI agents.

**Status: early development.** The backend for identity and tenancy works. Agents, runtime, tools, RAG, API keys, evaluations and the web UI are not built yet.

## Run it (Python 3.11+)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs for the interactive API. SQLite is used by default; set `DATABASE_URL` to use PostgreSQL (untested so far).

## Test

```bash
cd backend && python -m pytest
```

## What works

- Register, log in, log out (scrypt password hashes, hashed session tokens)
- Organizations with owner, admin and member roles
- Single-use invitations bound to an email address
- Tenant isolation and an audit log

## Roadmap

1. Finish foundation: PostgreSQL with pgvector, Alembic, Compose, CI
2. Finish identity: password reset, email verification, rate limiting, web UI
3. Agent versions, runtime, tools and MCP, RAG, publishing, evaluations, hardening
