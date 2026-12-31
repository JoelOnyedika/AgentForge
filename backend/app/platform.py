"""Workspaces (grouping agents) and background jobs."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from .agents import find
from .db import Audit, Job, Workspace
from .deps import current_user, db, membership, save

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["platform"])

class NewWorkspace(BaseModel):
    name: str = Field(min_length=1, max_length=60)

class Move(BaseModel):
    workspace_id: str | None = None

class NewJob(BaseModel):
    message: str = Field(min_length=1, max_length=20000)

@router.get("/workspaces")
def workspaces(org_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user)
    return [{"id": w.id, "name": w.name} for w in s.scalars(select(Workspace).where(Workspace.org_id == org_id))]

@router.post("/workspaces", status_code=201)
def create(org_id: str, body: NewWorkspace, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.write")
    w = Workspace(org_id=org_id, name=body.name)
    save(s, w, Audit(org_id=org_id, actor_id=user.id, action="workspace.created"), conflict="Name taken")
    return {"id": w.id, "name": w.name}

@router.put("/agents/{agent_id}/workspace", status_code=204)
def move(org_id: str, agent_id: str, body: Move, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.write")
    a = find(s, org_id, agent_id, editable=True)
    if body.workspace_id and not s.scalar(select(Workspace).where(Workspace.org_id == org_id, Workspace.id == body.workspace_id)):
        raise HTTPException(404, "Workspace not found")
    a.workspace_id = body.workspace_id
    save(s, a)

def view(j):
    return {"id": j.id, "status": j.status, "result": j.result}

@router.post("/agents/{agent_id}/jobs", status_code=202)
def queue(org_id: str, agent_id: str, body: NewJob, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.run")
    find(s, org_id, agent_id, editable=True)
    j = Job(org_id=org_id, agent_id=agent_id, user_id=user.id, input=body.message)
    save(s, j)
    return view(j)

@router.get("/jobs/{job_id}")
def job(org_id: str, job_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.run")
    j = s.scalar(select(Job).where(Job.org_id == org_id, Job.id == job_id, Job.user_id == user.id))
    if not j:
        raise HTTPException(404, "Job not found")
    return view(j)
