# Developer guide

## Layout

    backend/app/
      main.py         app, sign-in, organizations, invitations, audit
      deps.py         database session, current user, membership check, throttling
      permissions.py  which role may do what
      db.py           database models
      security.py     password and token hashing
      agents.py       drafts, publishing, archiving
      runs.py         provider keys and running an agent
      providers.py    model APIs and the tool loop
      tools.py        built-in tools
      knowledge.py    documents and search
      evals.py        evaluations
      mcp.py          MCP servers, approval, per-run toolbox
      keys.py         agent API keys and /invoke
    backend/migrations/  Alembic
    backend/tests/
    web/                 plain HTML, CSS and JavaScript, no build step

## Running locally

Python 3.11 or newer.

    cd backend
    python -m venv .venv
    source .venv/bin/activate      # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    alembic upgrade head
    uvicorn app.main:app --reload

In a second terminal, from the repository root: `python -m http.server 5500 -d web`.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Defaults to a local SQLite file. PostgreSQL URLs work too. |
| `ENCRYPTION_KEY` | 32+ characters. Required to save or use provider keys. |
| `WEB_ORIGIN` | Addresses allowed to call the API from a browser, comma separated. |
| `LOCAL_MODEL_URL` | An OpenAI-compatible local server, such as `http://localhost:11434/v1`. Enables `local:<model>`. |
| `TEST_DATABASE_URL` | Runs tests on another database. **It gets wiped.** |

The variables are read from the environment; `.env` files are not loaded.

## Rules to keep

**Tenant isolation.** Every route under an organization calls `membership()` first, and every query filters on `org_id` as well as the record ID. A non-member gets 404, so organization IDs cannot be probed. Add a cross-tenant test with each new route.

**Permissions** live in `permissions.py`. Do not compare role names in routes.

**Published versions are immutable.** This is enforced in SQLAlchemy, not by the database.

**Secrets.** Passwords use scrypt. Session tokens, invitations and API keys are stored as SHA-256 hashes. Provider keys are encrypted with a key derived from `ENCRYPTION_KEY`. Provider error bodies are not stored or returned.

**Untrusted text.** Document passages are marked as data in the prompt. That lowers the risk of prompt injection but does not remove it, so do not add tools with side effects without an approval step.

## What happens on a run

1. Check membership or API key, then load the latest published version.
2. Decrypt the organization's provider key.
3. Load up to 10 earlier turns from the same caller and conversation.
4. Find up to 4 document passages (BM25) and add them to the instructions.
5. Save the run as `running`, call the model, and execute any tool calls (at most 5 model calls).
6. Save the output, tokens, latency, tool calls and source names.

Runs are synchronous. A crash mid-run leaves the row as `running`.

## MCP

`mcp.py` uses the official Python SDK. URLs must be public `https`, and redirects are not followed. The address check happens before the connection, so DNS rebinding is still possible: restrict outbound network access if untrusted users can add servers. A changed tool definition loses its approval. `MCP_ALLOW_PRIVATE=1` allows local servers for development only.

## Changing the database

    alembic upgrade head
    alembic revision --autogenerate -m "what changed"

Read the generated file before committing it. **A new table must also enable row level security** (see migration 0007), otherwise Supabase's public Data API can read it.

## Adding things

**A tool:** add the function and its entry in `tools.py`, then add the name to the `Literal` list in `agents.py` and to the web form.

**An OpenAI-compatible provider:** add its base URL to `OPENAI_STYLE` in `providers.py` and an option in `web/index.html`.

## Tests

    cd backend && python -m pytest

Provider responses are faked, so no keys or network access are needed. `python tests/browser_smoke.py` walks through the web app in a headless browser (needs `pip install playwright` and `playwright install chromium`). GitHub Actions runs the suite on SQLite and PostgreSQL.

## Deployment

See the README. The API runs on AWS Lambda (`template.yaml`), the database on Supabase and the web files on Cloudflare Pages. This path has not been exercised yet.

## Known gaps

Confirmation before tool calls, embeddings and PDF upload, streaming, background jobs, password reset and email verification, database-level version protection, a threat model, backups and browser tests in CI.

## Sign-in modes

Without `SUPABASE_URL` and `SUPABASE_KEY`, the API keeps its own passwords. With both set, the web app signs in through Supabase, the API checks each token with Supabase and requires a confirmed email, and local sign-up and login are switched off. Existing accounts are matched by email.

To set up Supabase: copy the project URL and the publishable key into those two variables (never the secret key). Under Authentication, URL Configuration, add your web address to the redirect list. Add your own SMTP server before real users sign up: the built-in one only emails your project team and is heavily rate limited.

## Embeddings, workspaces and jobs

If an organization has saved an OpenAI key, new documents are embedded with `text-embedding-3-small` (the text is sent to OpenAI) and searched by cosine similarity (with pgvector on PostgreSQL, in Python on SQLite). PostgreSQL must have the `vector` extension available. Otherwise search is by keyword. Documents added before the key was saved must be uploaded again. Workspaces only group agents; they have no permissions of their own.

Background jobs: `POST .../agents/{id}/jobs`, then poll `.../jobs/{id}`. Run `python -m app.worker` to process them. The Lambda deployment does not run a worker.
