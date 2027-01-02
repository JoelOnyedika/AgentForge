"""Per-agent documents with keyword (BM25) retrieval. No embeddings yet."""
import base64, io, math, re
from pypdf import PdfReader
from collections import Counter
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select
from .agents import find
from .embeddings import cosine, embed
from .db import Audit, Chunk, Document
from .deps import current_user, db, membership, save

router = APIRouter(prefix="/api/v1/organizations/{org_id}/agents/{agent_id}/documents", tags=["knowledge"])
SIZE, OVERLAP, MAX_CHUNKS = 1200, 200, 500

class NewDocument(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1, max_length=200_000)
    shared: bool = False  # visible to every agent in the organization

def words(text):
    return [w for w in re.findall(r"\w+", text.lower()) if len(w) > 2]

def search(s, org_id, agent_id, query, top=4):
    """Return [(document name, chunk text)] for this tenant's agent only."""
    visible = (Chunk.org_id == org_id, or_(Chunk.agent_id == agent_id, Chunk.shared))
    if s.get_bind().dialect.name == "postgresql":
        missing = s.scalar(select(func.count()).select_from(Chunk).where(*visible, Chunk.embedding.is_(None)))
        if not missing and s.scalar(select(Chunk.id).where(*visible).limit(1)) and (q := embed(s, org_id, [query])):
            # exact search on purpose: an approximate index can drop results once filtered by tenant
            nearest = (select(Document.name, Chunk.text).join(Chunk, Chunk.document_id == Document.id)
                       .where(*visible).order_by(Chunk.embedding.cosine_distance(q[0])).limit(top))
            return [tuple(r) for r in s.execute(nearest)]
    rows = s.execute(select(Document.name, Chunk.text, Chunk.embedding).join(Chunk, Chunk.document_id == Document.id)
                     .where(Chunk.org_id == org_id, or_(Chunk.agent_id == agent_id, Chunk.shared))).all()
    if not rows:
        return []
    if all(v is not None for _, _, v in rows) and (q := embed(s, org_id, [query])):
        ranked = sorted(((cosine(q[0], v), i) for i, (_, _, v) in enumerate(rows)), reverse=True)[:top]
        return [(rows[i][0], rows[i][1]) for _, i in ranked]
    counts = [Counter(words(text)) for _, text, _ in rows]
    average = sum(sum(c.values()) for c in counts) / len(counts) or 1
    terms = set(words(query))
    seen = {t: sum(t in c for c in counts) for t in terms}

    def score(c):
        length = sum(c.values())
        return sum(math.log(1 + (len(counts) - seen[t] + 0.5) / (seen[t] + 0.5))
                   * c[t] * 2.2 / (c[t] + 1.2 * (0.25 + 0.75 * length / average))
                   for t in terms if c[t])

    ranked = sorted(((score(c), i) for i, c in enumerate(counts)), reverse=True)[:top]
    return [(rows[i][0], rows[i][1]) for points, i in ranked if points > 0]

@router.post("", status_code=201)
def add(org_id: str, agent_id: str, body: NewDocument, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.write")
    find(s, org_id, agent_id, editable=True)
    parts = [body.text[i:i + SIZE] for i in range(0, len(body.text), SIZE - OVERLAP)]
    used = s.scalar(select(func.count()).select_from(Chunk).where(Chunk.agent_id == agent_id))
    if used + len(parts) > MAX_CHUNKS:
        raise HTTPException(413, "This agent's knowledge is full")
    d = Document(org_id=org_id, agent_id=agent_id, name=body.name, shared=body.shared)
    vectors = embed(s, org_id, parts) or [None] * len(parts)
    s.add(d)
    s.flush()
    save(s, *[Chunk(org_id=org_id, agent_id=agent_id, document_id=d.id, position=n, text=t, shared=body.shared, embedding=vectors[n]) for n, t in enumerate(parts)],
         Audit(org_id=org_id, actor_id=user.id, action="document.added"))
    return {"id": d.id, "name": d.name, "chunks": len(parts)}

@router.get("")
def index(org_id: str, agent_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.read")
    find(s, org_id, agent_id)
    q = select(Document).where(Document.org_id == org_id, or_(Document.agent_id == agent_id, Document.shared))
    return [{"id": d.id, "name": d.name, "shared": d.shared} for d in s.scalars(q)]

@router.delete("/{document_id}", status_code=204)
def remove(org_id: str, agent_id: str, document_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.write")
    d = s.scalar(select(Document).where(Document.org_id == org_id, or_(Document.agent_id == agent_id, Document.shared), Document.id == document_id))
    if not d:
        raise HTTPException(404, "Document not found")
    s.execute(delete(Chunk).where(Chunk.document_id == d.id))
    s.delete(d)
    save(s, Audit(org_id=org_id, actor_id=user.id, action="document.deleted"))

class NewPdf(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    data: str = Field(max_length=5_500_000)  # base64, about 4 MB

@router.post("/pdf", status_code=201)
def add_pdf(org_id: str, agent_id: str, body: NewPdf, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.write")
    try:
        pages = PdfReader(io.BytesIO(base64.b64decode(body.data, validate=True))).pages[:100]
        text = "\n".join(p.extract_text() or "" for p in pages).strip()
    except Exception:  # malformed files raise many different errors
        raise HTTPException(422, "Could not read that PDF")
    if not text or len(text) > 200_000:
        raise HTTPException(422, "The PDF has no readable text, or too much of it")
    return add(org_id, agent_id, NewDocument(name=body.name, text=text), user, s)
