"""OpenAI embeddings, used when the organization has saved an OpenAI key."""
import math
import httpx
from fastapi import HTTPException
from sqlalchemy import select
from .db import Credential
from .security import cipher

def embed(s, org_id, texts):
    """One vector per text, or None so the caller falls back to keyword search."""
    c = s.scalar(select(Credential).where(Credential.org_id == org_id, Credential.provider == "openai"))
    if not c:
        return None
    try:
        key = cipher().decrypt(c.secret.encode()).decode()
        r = httpx.post("https://api.openai.com/v1/embeddings", headers={"Authorization": f"Bearer {key}"},
                       json={"model": "text-embedding-3-small", "input": texts}, timeout=30)
        return [d["embedding"] for d in r.json()["data"]] if r.status_code == 200 else None
    except (httpx.HTTPError, KeyError, ValueError, HTTPException, Exception):
        return None

def cosine(a, b):
    size = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / size if size else 0.0
