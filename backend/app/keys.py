import time
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from .agents import find
from .db import ApiKey, Audit, Run, now
from .deps import current_token, current_user, db, membership, save
from .runs import Message, execute, view
from .security import digest, new_token

router = APIRouter(prefix="/api/v1", tags=["api keys"])
PER_MINUTE = 20

class NewKey(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    allow_tools: bool = True
    expires_days: int | None = Field(None, ge=1, le=365)

@router.post("/organizations/{org_id}/agents/{agent_id}/keys", status_code=201)
def create(org_id: str, agent_id: str, body: NewKey, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "key.manage")
    find(s, org_id, agent_id, editable=True)
    raw = "af_" + new_token()
    k = ApiKey(org_id=org_id, agent_id=agent_id, created_by=user.id, name=body.name, digest=digest(raw), allow_tools=body.allow_tools,
               expires_at=time.time() + body.expires_days * 86400 if body.expires_days else None)
    save(s, k, Audit(org_id=org_id, actor_id=user.id, action="api_key.created"))
    return {"id": k.id, "key": raw}

@router.get("/organizations/{org_id}/agents/{agent_id}/keys")
def index(org_id: str, agent_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "key.manage")
    q = select(ApiKey).where(ApiKey.org_id == org_id, ApiKey.agent_id == agent_id)
    return [{"id": k.id, "name": k.name, "revoked": k.revoked, "allow_tools": k.allow_tools, "expires_at": k.expires_at, "created_at": k.created_at} for k in s.scalars(q)]

@router.delete("/organizations/{org_id}/keys/{key_id}", status_code=204)
def revoke(org_id: str, key_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "key.manage")
    k = s.scalar(select(ApiKey).where(ApiKey.org_id == org_id, ApiKey.id == key_id))
    if not k:
        raise HTTPException(404, "Key not found")
    k.revoked = True
    save(s, k, Audit(org_id=org_id, actor_id=user.id, action="api_key.revoked"))

@router.post("/invoke")
def invoke(body: Message, token: str = Depends(current_token), s=Depends(db)):
    """Call a published agent with its API key."""
    k = s.scalar(select(ApiKey).where(ApiKey.digest == digest(token)).with_for_update())
    if not k or k.revoked or (k.expires_at and k.expires_at < time.time()):
        raise HTTPException(401, "Invalid API key")
    recent = s.scalar(select(func.count()).select_from(Run).where(Run.api_key_id == k.id, Run.created_at > now() - timedelta(minutes=1)))
    if recent >= PER_MINUTE:
        raise HTTPException(429, "Rate limit reached", headers={"Retry-After": "60"})
    return execute(s, k.org_id, k.agent_id, body, k.created_by, k.id, k.allow_tools)
