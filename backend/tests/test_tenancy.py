import os, tempfile
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/t.db"
from fastapi.testclient import TestClient
from app.main import app

c = TestClient(app)
API = "/api/v1"

def user(email):
    body = {"email": email, "password": "long-password-1"}
    assert c.post(f"{API}/auth/register", json=body).status_code == 201
    return {"Authorization": "Bearer " + c.post(f"{API}/auth/login", json=body).json()["token"]}

def test_isolation_roles_invites_and_logout():
    a, b, m = user("a@example.com"), user("b@example.com"), user("m@example.com")
    org = c.post(f"{API}/organizations", json={"name": "Acme", "slug": "acme"}, headers=a).json()["id"]
    base = f"{API}/organizations/{org}"
    for path in ("members", "audit"):
        assert c.get(f"{base}/{path}", headers=b).status_code == 404
        assert c.get(f"{base}/{path}").status_code == 401
    assert c.post(f"{base}/invitations", json={"email": "b@example.com"}, headers=b).status_code == 404
    token = c.post(f"{base}/invitations", json={"email": "m@example.com"}, headers=a).json()["token"]
    assert c.post(f"{API}/invitations/accept", json={"token": token}, headers=b).status_code == 404
    assert c.post(f"{API}/invitations/accept", json={"token": token}, headers=m).status_code == 200
    assert c.post(f"{API}/invitations/accept", json={"token": token}, headers=m).status_code == 404
    assert c.get(f"{base}/members", headers=m).status_code == 200
    assert c.get(f"{base}/audit", headers=m).status_code == 403
    assert c.post(f"{base}/invitations", json={"email": "x@example.com"}, headers=m).status_code == 403
    assert c.post(f"{API}/auth/logout", headers=m).status_code == 204
    assert c.get(f"{API}/me", headers=m).status_code == 401
