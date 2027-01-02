# Decisions

**One application, not microservices.** One developer and one deployment. Modules keep the boundaries.

**Tenant isolation in application code.** Every query filters by organization and tests cross tenants. Database policies would add a second layer and are not built.

**Published versions are copies.** Runs always use a published version, so editing a draft cannot change a live agent.

**Keyword search by default, embeddings if there is an OpenAI key.** The app has to work with no paid services. Vectors are compared in Python, which is fine at 500 passages per agent and would need pgvector beyond that.

**Tools ask before acting.** MCP tools can change real data, so approval stores the exact arguments and runs them once.

**A database table as the job queue.** No extra service to run or pay for. A worker claims a job with a conditional update.

**AWS Lambda, Supabase, Cloudflare Pages.** Chosen to cost nothing at low use without a server that sleeps for a long time.

**Plain JavaScript web app.** No build step, so it was quick to ship. The spec asks for a fuller frontend stack.
