"""Supabase Auth, used when SUPABASE_URL and SUPABASE_KEY are set."""
import os
import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .db import User

def config():
    url, key = os.getenv("SUPABASE_URL", "").rstrip("/"), os.getenv("SUPABASE_KEY", "")
    return (url, key) if url and key else None

def user_from_token(s, token: str) -> User:
    url, key = config()
    try:
        r = httpx.get(f"{url}/auth/v1/user", headers={"apikey": key, "Authorization": f"Bearer {token}"}, timeout=10)
    except httpx.HTTPError:
        raise HTTPException(503, "Sign-in service unavailable")
    data = r.json() if r.status_code == 200 else {}
    email = (data.get("email") or "").lower()
    if not email or not data.get("email_confirmed_at"):
        raise HTTPException(401, "Not signed in")
    user = s.scalar(select(User).where(User.email == email))
    if not user:
        user = User(email=email, password="00:00")  # no local password
        try:
            s.add(user)
            s.commit()
        except IntegrityError:  # two first requests at once
            s.rollback()
            user = s.scalar(select(User).where(User.email == email))
    return user
