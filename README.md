# AgentForge

A multi-tenant platform for building AI agents: versioned agents, documents, MCP tools, evaluations and API keys.

**Status: early development.** Runs locally. The deployment steps have not been tried on real cloud accounts, and there has been no security review.

[User guide](docs/USER_GUIDE.md) · [Developer guide](docs/DEVELOPER.md) · [Decisions](docs/DECISIONS.md) · [Threat model](docs/THREAT_MODEL.md) · [Operations](docs/OPERATIONS.md) · [Progress](docs/PROGRESS.md)

## Install on your computer

You need Git and Python 3.11 or newer.

```bash
git clone https://github.com/JoelOnyedika/AgentForge.git
cd AgentForge/backend
python -m venv .venv
```

Activate it: `.venv\Scripts\Activate.ps1` (Windows PowerShell) or `source .venv/bin/activate` (macOS, Linux). If PowerShell blocks the script, run `Set-ExecutionPolicy -Scope Process RemoteSigned`.

```bash
pip install -r requirements.txt
```

Set the two variables. PowerShell:

```powershell
$env:ENCRYPTION_KEY = "put-32-or-more-random-characters-here"
$env:WEB_ORIGIN = "http://localhost:5500"
```

macOS or Linux: `export ENCRYPTION_KEY=...` and `export WEB_ORIGIN=...`.

```bash
alembic upgrade head
uvicorn app.main:app
```

In a second terminal, from the `AgentForge` folder: `python -m http.server 5500 -d web`. Open http://localhost:5500.

For background jobs, run `python -m app.worker` in a third terminal with the same variables and the virtual environment active.

Try it without a provider key by setting an agent's model to `mock:echo`.

### With Docker

`docker compose up --build` starts PostgreSQL, the API and the worker. Serve `web/` as above. This setup has not been run yet.

### Updating

```bash
git pull
pip install -r requirements.txt   # in backend/, environment active
alembic upgrade head
```

## Deploy

AWS Lambda runs the API, Supabase holds the database and sign-in, Cloudflare Pages serves the website. Never commit or share the keys below.

1. **AWS.** Create an account on the Paid plan and set a budget alert (Billing → Budgets). Under IAM create a user `agentforge-deploy`, attach `AdministratorAccess`, and create an access key. Lambda has a free allowance; usage above it is billed.
2. **Supabase.** Create a project in West EU (Ireland) with a password of letters and numbers only. From **Connect**, copy the *Transaction pooler* string and put the password in it. Copy the Project URL and publishable key.
3. **GitHub** → Settings → Secrets and variables → Actions.
   - Secrets: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `DATABASE_URL`, `ENCRYPTION_KEY` (make one with `python -c "import secrets; print(secrets.token_urlsafe(48))"` and keep a copy)
   - Variables: `SUPABASE_URL`, `SUPABASE_KEY`
4. **Actions → Deploy API → Run workflow.** Copy the API URL printed at the end of the Deploy step.
5. Put that URL in `web/config.js` without a trailing slash, commit and push.
6. **Cloudflare** → create a Pages project from this repository. No build command; output directory `web`.
7. Add the GitHub variables `WEB_ORIGIN` (your Pages address, no trailing slash) and `API_URL`, then run **Deploy API** again.
8. **Supabase** → Authentication → URL Configuration: set the Pages address as Site URL and redirect URL.
9. **Email.** To send sign-up mail to anyone, add SMTP under Authentication → Emails. With Brevo: host `smtp-relay.brevo.com`, port `587`, your SMTP login and key, and a verified sender.

Check it: open `API_URL/health/db` (should say ok), then sign up on the website.

## When something fails

| Problem | Fix |
|---|---|
| Browser shows "Failed to fetch" | `WEB_ORIGIN` must match the website address exactly; redeploy after changing it |
| 404 on the website locally | Start the web server from the `AgentForge` folder, with `-d web` |
| `Server needs ENCRYPTION_KEY` | Set it in the terminal that runs the API |
| Deploy fails | Open the failed step in Actions and read the last red lines |
| Deployed API errors | AWS CloudWatch → Log groups → `/aws/lambda/agentforge-...` |

## Test

```bash
cd backend && python -m pytest
```

The tests use fake model replies. `python tests/browser_smoke.py` checks the web app in a headless browser (`pip install playwright`, then `playwright install chromium`).
