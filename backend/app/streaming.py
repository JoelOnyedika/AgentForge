"""Streamed replies (server-sent events) and cancellation."""
import json, time
import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from . import providers
from .db import Run, Session
from .deps import current_user, db, membership, save
from .runs import Message, prepare, view

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["runtime"])

def event(data):
    return "data: " + json.dumps(data, default=str) + "\n\n"

@router.post("/agents/{agent_id}/stream")
def stream(org_id: str, agent_id: str, body: Message, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.run")
    r, args, tools = prepare(s, org_id, agent_id, body, user.id)

    def generate():
        start, text, count = time.monotonic(), "", 0
        yield event({"run_id": r.id, "conversation_id": r.conversation_id})
        with Session() as own:
            row = own.get(Run, r.id)
            try:
                if tools:  # the tool loop is not streamed: send the answer in one piece
                    text, row.input_tokens, row.output_tokens, row.tool_calls = providers.complete(*args, tools)
                    yield event({"delta": text})
                else:
                    for delta, tokens_in, tokens_out in providers.stream(*args):
                        row.input_tokens, row.output_tokens = max(row.input_tokens, tokens_in), max(row.output_tokens, tokens_out)
                        if delta:
                            text, count = text + delta, count + 1
                            yield event({"delta": delta})
                        if count % 10 == 9 and own.scalar(select(Run.status).where(Run.id == r.id)) == "cancelled":
                            break
                own.expire(row, ["status"])
                if row.status != "cancelled":
                    row.status = "completed"
            except providers.ProviderError as e:
                row.status, row.error = "failed", str(e)
            row.output, row.latency_ms = text, int((time.monotonic() - start) * 1000)
            own.commit()
            yield event({"done": view(row)})

    return StreamingResponse(generate(), media_type="text/event-stream")

@router.post("/runs/{run_id}/cancel", status_code=204)
def cancel(org_id: str, run_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.run")
    r = s.scalar(select(Run).where(Run.org_id == org_id, Run.id == run_id, Run.user_id == user.id))
    if not r:
        raise HTTPException(404, "Run not found")
    if r.status == "running":
        r.status = "cancelled"
        save(s, r)
