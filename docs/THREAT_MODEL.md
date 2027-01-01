# Threat model

A first pass by the people building it, not an independent review.

| Threat | What is in place | What is still open |
|---|---|---|
| One tenant reading another's data | Membership check and `org_id` filter on routes; cross-tenant tests | Isolation depends on application code. No database policies per tenant |
| Password guessing | scrypt, attempt limits by email and IP | No two-factor sign-in. Registration limit is per IP only |
| Stolen provider or MCP keys | Encrypted at rest, never returned | One `ENCRYPTION_KEY` for everything, no rotation |
| Stolen agent API key | Stored hashed, revocable, can expire, about 20 calls a minute | The limit is approximate. A key without the tool block can trigger tools |
| Prompt injection from documents or tool results | Excerpts marked as data; new MCP tools ask a person first | Cannot be prevented. A tool with confirmation off runs unattended |
| Server-side request forgery through MCP | Public https only, no redirects | DNS rebinding. Restrict outbound traffic in production |
| Running up a provider bill | Limits on API keys | Signed-in users have no run limit or spending cap |
| Script injection in the web app | Text is inserted as text, not HTML; content security policy on Pages | Tokens are in `sessionStorage` |
| Data sent to third parties | Only to providers and tools the organization configured | No redaction or retention settings |
