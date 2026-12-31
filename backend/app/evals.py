"""Deterministic evaluations against the latest published version."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from .agents import find
from .db import Dataset, Evaluation
from .deps import current_user, db, membership, save
from .runs import Message, execute

router = APIRouter(prefix="/api/v1/organizations/{org_id}/agents/{agent_id}/evaluations", tags=["evaluations"])

class Case(BaseModel):
    input: str = Field(min_length=1, max_length=2000)
    expect: str = Field(min_length=1, max_length=500)

class Suite(BaseModel):
    cases: list[Case] = Field(min_length=1, max_length=8)

def view(e):
    return {k: getattr(e, k) for k in ("id", "version", "passed", "total", "results", "created_at")}

@router.post("", status_code=201)
def evaluate(org_id: str, agent_id: str, body: Suite, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.run")
    results, version = [], 0
    for case in body.cases:
        r = execute(s, org_id, agent_id, Message(message=case.input), user.id)
        version = r["version"]
        ok = r["status"] == "completed" and case.expect.lower() in r["output"].lower()
        results.append({"input": case.input, "expect": case.expect, "output": r["output"] or r["error"], "passed": ok})
    e = Evaluation(org_id=org_id, agent_id=agent_id, version=version, results=results,
                   passed=sum(x["passed"] for x in results), total=len(results))
    save(s, e)
    return view(e)

@router.get("")
def index(org_id: str, agent_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.read")
    find(s, org_id, agent_id)
    q = select(Evaluation).where(Evaluation.org_id == org_id, Evaluation.agent_id == agent_id).order_by(Evaluation.created_at.desc())
    return [view(e) for e in s.scalars(q.limit(20))]

class NamedSuite(Suite):
    name: str = Field(min_length=1, max_length=60)

@router.put("/sets")
def save_set(org_id: str, agent_id: str, body: NamedSuite, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.write")
    find(s, org_id, agent_id, editable=True)
    d = s.scalar(select(Dataset).where(Dataset.org_id == org_id, Dataset.agent_id == agent_id, Dataset.name == body.name))
    d = d or Dataset(org_id=org_id, agent_id=agent_id, name=body.name)
    d.cases = [c.model_dump() for c in body.cases]
    save(s, d)
    return {"id": d.id}

@router.get("/sets")
def sets(org_id: str, agent_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.read")
    q = select(Dataset).where(Dataset.org_id == org_id, Dataset.agent_id == agent_id)
    return [{"id": d.id, "name": d.name, "cases": d.cases} for d in s.scalars(q)]
