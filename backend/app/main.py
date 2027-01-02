import os, time
from typing import Literal
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .db import Audit, Invite, Member, Org, Token, User
from .agents import router as agents
from .runs import router as runs
from .evals import router as evals
from .platform import router as platform
from .streaming import router as streaming
from .mcp_oauth import router as mcp_oauth
from .mcp import router as mcp
from .keys import router as keys
from .knowledge import router as knowledge
from .deps import current_token, current_user, db, membership, save, throttle, client_ip
from . import supabase
from .security import check_password, digest, hash_password, new_token

app = FastAPI(title="AgentForge", version="0.14.0")
app.include_router(agents)
app.include_router(runs)
app.include_router(keys)
app.include_router(knowledge)
app.include_router(evals)
app.include_router(mcp)
app.include_router(mcp_oauth)
app.include_router(streaming)
app.include_router(platform)

@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = "no-store"
    return response
app.add_middleware(CORSMiddleware, allow_origins=[o for o in os.getenv("WEB_ORIGIN", "").split(",") if o],
                   allow_methods=["*"], allow_headers=["Authorization", "Content-Type"])

class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)

class NewOrg(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    slug: str = Field(pattern=r"^[a-z0-9-]{2,40}$")

class NewInvite(BaseModel):
    email: EmailStr
    role: Literal["admin", "developer", "viewer"] = "viewer"

class Accept(BaseModel):
    token: str

@app.get("/health/db")
def health_db(s=Depends(db)):
    s.execute(select(1))
    return {"status": "ok"}

@app.get("/health")
def health():
    return {"status": "ok"}

def local_only():
    if supabase.config():
        raise HTTPException(404, "Sign in through Supabase")

@app.get("/api/v1/config")
def public_config():
    url, key = supabase.config() or ("", "")
    return {"supabase_url": url, "supabase_key": key}  # both are safe to publish

@app.post("/api/v1/auth/register", status_code=201)
def register(body: Credentials, request: Request, s=Depends(db)):
    local_only()
    throttle(s, f"register:{client_ip(request)}", 50, 3600)
    u = User(email=body.email.lower(), password=hash_password(body.password))
    save(s, u, conflict="Email already registered")
    return {"id": u.id, "email": u.email}

@app.post("/api/v1/auth/login")
def login(body: Credentials, request: Request, s=Depends(db)):
    local_only()
    throttle(s, f"login:{body.email.lower()}:{client_ip(request)}", 10, 900)
    u = s.scalar(select(User).where(User.email == body.email.lower()))
    if not u or not check_password(body.password, u.password):
        raise HTTPException(401, "Wrong email or password")
    raw = new_token()
    save(s, Token(user_id=u.id, digest=digest(raw), expires=time.time() + 86400))
    return {"token": raw}

@app.post("/api/v1/auth/logout", status_code=204)
def logout(token: str = Depends(current_token), user=Depends(current_user), s=Depends(db)):
    row = s.scalar(select(Token).where(Token.digest == digest(token)))
    if row:
        s.delete(row)
        s.commit()

@app.get("/api/v1/me")
def me(user=Depends(current_user), s=Depends(db)):
    rows = s.execute(select(Org, Member.role).join(Member, Member.org_id == Org.id).where(Member.user_id == user.id))
    return {"email": user.email, "name": user.name, "organizations": [{"id": o.id, "slug": o.slug, "role": r} for o, r in rows]}

class Profile(BaseModel):
    name: str = Field(max_length=80)

@app.patch("/api/v1/me", status_code=204)
def update_me(body: Profile, user=Depends(current_user), s=Depends(db)):
    s.get(User, user.id).name = body.name
    s.commit()

@app.post("/api/v1/organizations", status_code=201)
def create_org(body: NewOrg, user=Depends(current_user), s=Depends(db)):
    o = Org(name=body.name, slug=body.slug)
    try:
        s.add(o); s.flush()
    except IntegrityError:
        raise HTTPException(409, "Slug taken")
    save(s, Member(org_id=o.id, user_id=user.id, role="owner"), Audit(org_id=o.id, actor_id=user.id, action="organization.created"))
    return {"id": o.id, "slug": o.slug}

@app.get("/api/v1/organizations/{org_id}/members")
def members(org_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user)
    rows = s.execute(select(User.id, User.email, Member.role).join(Member, Member.user_id == User.id).where(Member.org_id == org_id))
    return [{"id": i, "email": e, "role": r} for i, e, r in rows]

@app.delete("/api/v1/organizations/{org_id}/members/{user_id}", status_code=204)
def remove_member(org_id: str, user_id: str, user=Depends(current_user), s=Depends(db)):
    mine = membership(s, org_id, user, "member.invite")
    m = s.scalar(select(Member).where(Member.org_id == org_id, Member.user_id == user_id))
    if not m:
        raise HTTPException(404, "Member not found")
    if m.role == "owner" or (m.role == "admin" and mine.role != "owner"):
        raise HTTPException(403, "Not allowed")
    s.delete(m)
    save(s, Audit(org_id=org_id, actor_id=user.id, action="member.removed"))

@app.post("/api/v1/organizations/{org_id}/invitations", status_code=201)
def invite(org_id: str, body: NewInvite, user=Depends(current_user), s=Depends(db)):
    m = membership(s, org_id, user, "member.invite")
    if body.role == "admin" and m.role != "owner":
        raise HTTPException(403, "Only owners can invite admins")
    raw = new_token()
    save(s, Invite(org_id=org_id, email=body.email.lower(), role=body.role, digest=digest(raw), expires=time.time() + 7 * 86400),
         Audit(org_id=org_id, actor_id=user.id, action="member.invited"))
    return {"token": raw}  # shown once; no email provider yet

@app.post("/api/v1/invitations/accept")
def accept(body: Accept, user=Depends(current_user), s=Depends(db)):
    i = s.scalar(select(Invite).where(Invite.digest == digest(body.token)).with_for_update())
    if not i or i.used or i.expires < time.time() or i.email != user.email:
        raise HTTPException(404, "Invitation not found")
    i.used = True
    save(s, Member(org_id=i.org_id, user_id=user.id, role=i.role), Audit(org_id=i.org_id, actor_id=user.id, action="member.joined"), conflict="Already a member")
    return {"organization_id": i.org_id, "role": i.role}

class NewOwner(BaseModel):
    user_id: str

@app.post("/api/v1/organizations/{org_id}/owner", status_code=204)
def transfer(org_id: str, body: NewOwner, user=Depends(current_user), s=Depends(db)):
    mine = membership(s, org_id, user)
    theirs = s.scalar(select(Member).where(Member.org_id == org_id, Member.user_id == body.user_id))
    if mine.role != "owner":
        raise HTTPException(403, "Only the owner can do that")
    if not theirs or theirs.user_id == user.id:
        raise HTTPException(404, "Member not found")
    mine.role, theirs.role = "admin", "owner"
    save(s, mine, theirs, Audit(org_id=org_id, actor_id=user.id, action="ownership.transferred"))

@app.get("/api/v1/organizations/{org_id}/audit")
def audit(org_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "audit.read")
    return [{"action": a.action, "actor_id": a.actor_id, "at": a.created_at} for a in s.scalars(select(Audit).where(Audit.org_id == org_id).order_by(Audit.created_at))]
