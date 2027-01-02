from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from .mcp import available
from .db import Agent, AgentVersion, Audit
from .deps import current_user, db, membership, save

router = APIRouter(prefix="/api/v1/organizations/{org_id}/agents", tags=["agents"])
FIELDS = ("name", "instructions", "model", "temperature", "tools")

class Config(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    instructions: str = Field(min_length=1, max_length=20000)
    model: str = Field(min_length=1, max_length=100)
    temperature: float = Field(0.7, ge=0, le=2)
    tools: list[str] = Field(default_factory=list, max_length=20)

def view(a):
    return {"id": a.id, "archived": a.archived, "workspace_id": a.workspace_id, **{f: getattr(a, f) for f in FIELDS}}

def find(s, org_id, agent_id, editable=False):
    a = s.scalar(select(Agent).where(Agent.org_id == org_id, Agent.id == agent_id).with_for_update())
    if not a:
        raise HTTPException(404, "Agent not found")
    if editable and a.archived:
        raise HTTPException(409, "Agent is archived")
    return a

def check_tools(s, org_id, names):
    if set(names) - {t["id"] for t in available(s, org_id)}:
        raise HTTPException(422, "Unknown or unapproved tool")

def log(org_id, user, action):
    return Audit(org_id=org_id, actor_id=user.id, action=action)

@router.post("", status_code=201)
def create(org_id: str, body: Config, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.write")
    check_tools(s, org_id, body.tools)
    a = Agent(org_id=org_id, **body.model_dump())
    save(s, a, log(org_id, user, "agent.created"), conflict="Agent name taken")
    return view(a)

@router.get("")
def index(org_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.read")
    return [view(a) for a in s.scalars(select(Agent).where(Agent.org_id == org_id).order_by(Agent.created_at))]

@router.put("/{agent_id}")
def update(org_id: str, agent_id: str, body: Config, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.write")
    a = find(s, org_id, agent_id, editable=True)
    check_tools(s, org_id, body.tools)
    for k, v in body.model_dump().items():
        setattr(a, k, v)
    save(s, a, log(org_id, user, "agent.updated"), conflict="Agent name taken")
    return view(a)

@router.post("/{agent_id}/publish", status_code=201)
def publish(org_id: str, agent_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.write")
    a = find(s, org_id, agent_id, editable=True)
    n = (s.scalar(select(func.max(AgentVersion.number)).where(AgentVersion.agent_id == a.id)) or 0) + 1
    v = AgentVersion(org_id=org_id, agent_id=a.id, number=n, instructions=a.instructions, model=a.model, temperature=a.temperature, tools=list(a.tools))
    save(s, v, log(org_id, user, "agent.published"), conflict="Publish clashed, retry")
    return {"number": n}

@router.get("/{agent_id}/versions")
def versions(org_id: str, agent_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.read")
    find(s, org_id, agent_id)
    q = select(AgentVersion).where(AgentVersion.org_id == org_id, AgentVersion.agent_id == agent_id).order_by(AgentVersion.number)
    return [{f: getattr(v, f) for f in ("number", "instructions", "model", "temperature", "tools", "created_at")} for v in s.scalars(q)]

@router.post("/{agent_id}/archive")
def archive(org_id: str, agent_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.write")
    a = find(s, org_id, agent_id, editable=True)
    a.archived = True
    save(s, a, log(org_id, user, "agent.archived"))
    return view(a)

@router.post("/{agent_id}/unarchive")
def unarchive(org_id: str, agent_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.write")
    a = find(s, org_id, agent_id)
    a.archived = False
    save(s, a, log(org_id, user, "agent.unarchived"))
    return view(a)
