import httpx
from test_tenancy import API, c

def test_supabase_mode(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "public-key")
    people = {"good": {"email": "Sup@Example.com", "email_confirmed_at": "2026-01-01"}, "unconfirmed": {"email": "n@example.com"},
              "mate": {"email": "mate@example.com", "email_confirmed_at": "2026-01-01"}}
    def fake(url, headers, timeout):
        token = headers["Authorization"].removeprefix("Bearer ")
        return httpx.Response(200 if token in people else 401, json=people.get(token, {}))
    monkeypatch.setattr(httpx, "get", fake)
    h = lambda t: {"Authorization": f"Bearer {t}"}
    assert c.get(f"{API}/me", headers=h("good")).json()["email"] == "sup@example.com"
    for bad in ("unconfirmed", "forged"):
        assert c.get(f"{API}/me", headers=h(bad)).status_code == 401
    assert c.post(f"{API}/auth/register", json={"email": "a@b.co", "password": "long-password-1"}).status_code == 404

    org = f"{API}/organizations/" + c.post(f"{API}/organizations", json={"name": "Sup", "slug": "sup"}, headers=h("good")).json()["id"]
    invite = c.post(f"{org}/invitations", json={"email": "mate@example.com", "role": "admin"}, headers=h("good")).json()
    assert c.post(f"{API}/invitations/accept", json=invite, headers=h("mate")).status_code == 200
    ids = {m["email"]: m["id"] for m in c.get(f"{org}/members", headers=h("good")).json()}
    assert c.delete(f"{org}/members/{ids['sup@example.com']}", headers=h("mate")).status_code == 403
    assert c.delete(f"{org}/members/{ids['mate@example.com']}", headers=h("good")).status_code == 204
    assert c.get(f"{org}/members", headers=h("mate")).status_code == 404
