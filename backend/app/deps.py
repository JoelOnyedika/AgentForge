import json, os, time
from datetime import timedelta
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from .db import Attempt, now, Member, Session, Token, User
from .permissions import POLICY
from .security import digest
from . import supabase

def db():
    with Session() as s:
        yield s

bearer = HTTPBearer(auto_error=False)

def current_token(c: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str:
    return c.credentials if c else ""

def current_user(token: str = Depends(current_token), s=Depends(db)) -> User:
    if supabase.config():
        return supabase.user_from_token(s, token)
    t = s.scalar(select(Token).where(Token.digest == digest(token)))
    if not t or t.expires < time.time():
        raise HTTPException(401, "Not signed in")
    return s.get(User, t.user_id)

def membership(s, org_id, user, action="org.read") -> Member:
    m = s.scalar(select(Member).where(Member.org_id == org_id, Member.user_id == user.id))
    if not m:  # same answer for missing and foreign organizations
        raise HTTPException(404, "Organization not found")
    if m.role not in POLICY[action]:
        raise HTTPException(403, "Not allowed")
    return m

def save(s, *rows, conflict="Already exists"):
    try:
        s.add_all(rows); s.commit()
    except IntegrityError:
        raise HTTPException(409, conflict)

def throttle(s, key: str, limit: int, seconds: int):
    since = now() - timedelta(seconds=seconds)
    if s.scalar(select(func.count()).select_from(Attempt).where(Attempt.key == key, Attempt.created_at > since)) >= limit:
        raise HTTPException(429, "Too many attempts, try again later", headers={"Retry-After": str(seconds)})
    s.add(Attempt(key=key))
    s.commit()

def client_ip(request) -> str:
    """On Lambda the socket is local; the adapter passes the real address in a header."""
    if os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        try:
            return json.loads(request.headers["x-amzn-request-context"])["http"]["sourceIp"]
        except (KeyError, ValueError, TypeError):
            return "unknown"
    return request.client.host
