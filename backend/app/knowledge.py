"""Per-agent documents with keyword (BM25) retrieval. No embeddings yet."""
import math, re
from collections import Counter
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from .agents import find
from .db import Audit, Chunk, Document
from .deps import current_user, db, membership, save

router = APIRouter(prefix="/api/v1/organizations/{org_id}/agents/{agent_id}/documents", tags=["knowledge"])
SIZE, OVERLAP, MAX_CHUNKS = 1200, 200, 500

class NewDocument(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1, max_length=200_000)

def words(text):
    return [w for w in re.findall(r"\w+", text.lower()) if len(w) > 2]

def search(s, org_id, agent_id, query, top=4):
    """Return [(document name, chunk text)] for this tenant's agent only."""
    rows = s.execute(select(Document.name, Chunk.text).join(Chunk, Chunk.document_id == Document.id)
                     .where(Chunk.org_id == org_id, Chunk.agent_id == agent_id)).all()
    if not rows:
        return []
    counts = [Counter(words(text)) for _, text in rows]
    average = sum(sum(c.values()) for c in counts) / len(counts) or 1
    terms = set(words(query))
    seen = {t: sum(t in c for c in counts) for t in terms}

    def score(c):
        length = sum(c.values())
        return sum(math.log(1 + (len(counts) - seen[t] + 0.5) / (seen[t] + 0.5))
                   * c[t] * 2.2 / (c[t] + 1.2 * (0.25 + 0.75 * length / average))
                   for t in terms if c[t])

    ranked = sorted(((score(c), i) for i, c in enumerate(counts)), reverse=True)[:top]
    return [tuple(rows[i]) for points, i in ranked if points > 0]

@router.post("", status_code=201)
def add(org_id: str, agent_id: str, body: NewDocument, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.write")
    find(s, org_id, agent_id, editable=True)
    parts = [body.text[i:i + SIZE] for i in range(0, len(body.text), SIZE - OVERLAP)]
    used = s.scalar(select(func.count()).select_from(Chunk).where(Chunk.agent_id == agent_id))
    if used + len(parts) > MAX_CHUNKS:
        raise HTTPException(413, "This agent's knowledge is full")
    d = Document(org_id=org_id, agent_id=agent_id, name=body.name)
    s.add(d)
    s.flush()
    save(s, *[Chunk(org_id=org_id, agent_id=agent_id, document_id=d.id, position=n, text=t) for n, t in enumerate(parts)],
         Audit(org_id=org_id, actor_id=user.id, action="document.added"))
    return {"id": d.id, "name": d.name, "chunks": len(parts)}

@router.get("")
def index(org_id: str, agent_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.read")
    find(s, org_id, agent_id)
    q = select(Document).where(Document.org_id == org_id, Document.agent_id == agent_id)
    return [{"id": d.id, "name": d.name} for d in s.scalars(q)]

@router.delete("/{document_id}", status_code=204)
def remove(org_id: str, agent_id: str, document_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.write")
    d = s.scalar(select(Document).where(Document.org_id == org_id, Document.agent_id == agent_id, Document.id == document_id))
    if not d:
        raise HTTPException(404, "Document not found")
    s.execute(delete(Chunk).where(Chunk.document_id == d.id))
    s.delete(d)
    save(s, Audit(org_id=org_id, actor_id=user.id, action="document.deleted"))
