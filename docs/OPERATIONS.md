# Operations

## Back up

    pg_dump --format=custom --no-owner "$DATABASE_URL" > agentforge.dump

Use the plain `postgresql://` form of the address, and Supabase's session pooler or direct connection. Keep `ENCRYPTION_KEY` somewhere separate: without it, saved provider keys cannot be recovered.

## Restore

Into an empty database:

    pg_restore --no-owner --dbname "$TARGET_URL" agentforge.dump

## Background jobs

Run `python -m app.worker` next to the API. A job left `running` after a crash is not retried; queue it again.

## Rotating the encryption key

Set `ENCRYPTION_KEY` to `new-key,old-key` and redeploy. Save each provider key and MCP token again, then remove the old key.

## On AWS

The API runs behind the Lambda Web Adapter so replies can stream. A second function processes background jobs once a minute, so a job can wait up to a minute to start. `DAILY_RUN_LIMIT` (default 500 per organization) is not yet passed through the template.
