# AgentForge

Multi-tenant, self-hostable platform for building and running AI agents.

**Status: early development.** It runs locally with agents, knowledge, MCP tools, evaluations and API keys. It has not been deployed or security reviewed.

Read the [user guide](docs/USER_GUIDE.md), [developer guide](docs/DEVELOPER.md), [threat model](docs/THREAT_MODEL.md) or [operations notes](docs/OPERATIONS.md).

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

## Deploy free (AWS Lambda, Supabase, Cloudflare Pages)

None of this has been deployed yet.

1. **Supabase:** create a project. Copy the *transaction pooler* connection string (port 6543), with your database password in it.
2. **AWS:** choose the **Paid plan** (the Free plan closes the account after 6 months). Lambda's always-free allowance covers light use, but you can be billed above it, so set a budget alert. Create an IAM user with an access key. `AdministratorAccess` is the quick route and is very powerful, so never share the key.
3. **GitHub** → Settings → Secrets and variables → Actions. Secrets: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `DATABASE_URL`, `ENCRYPTION_KEY` (32+ random characters).
4. Actions → **Deploy API** → Run workflow. The log prints the API URL.
5. Put that URL in `web/config.js`, and save it as the Actions variable `API_URL`.
6. **Cloudflare Pages:** connect this repository, leave the build command empty, output directory `web`.
7. Save your Pages address as the Actions variable `WEB_ORIGIN`, then run **Deploy API** again.

Supabase pauses idle free projects, so a daily job calls the API once `API_URL` is set.

## Try an agent (in /docs)

1. Register, then log in. Press **Authorize** and paste the token.
2. Create an organization and keep its `id`.
3. `PUT .../providers/groq` with your API key (or `xai`, `openai`, `anthropic`).
4. Create an agent with `model` set to `groq:openai/gpt-oss-120b`.
5. Publish it, then call `.../run` with a message.

Running locally, set `ENCRYPTION_KEY` to any random string of 32 or more characters.

## Call an agent from your app

```bash
curl -X POST "$API_URL/api/v1/invoke" -H "Authorization: Bearer af_..." \
  -H "Content-Type: application/json" -d '{"message": "Hello"}'
```

Send back the returned `conversation_id` to continue the conversation.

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
- Text and Markdown documents per agent, searched by keyword and passed to the model as sources
- MCP servers over Streamable HTTP, with per-tool approval
- Built-in calculator and clock tools, with each call recorded on the run
- Conversations that remember the last 10 turns
- Per-agent API keys (revocable, stored hashed), limited to about 20 calls a minute
- Agents: create, edit, publish numbered versions, archive (API only)

## Roadmap

1. Finish foundation: pgvector, CI, verify Compose
2. Finish identity: password reset, email verification, rate limiting, web UI
3. Fuller web UI, streaming and conversations, tools and MCP, RAG, publishing, evaluations, hardening
