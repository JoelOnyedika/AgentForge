import os
import httpx
from test_tenancy import API, c, user

def test_evaluation_and_login_limit(monkeypatch):
    os.environ["ENCRYPTION_KEY"] = "t" * 40
    a, b = user("eval@example.com"), user("evalspy@example.com")
    org = f"{API}/organizations/" + c.post(f"{API}/organizations", json={"name": "Eval", "slug": "eval"}, headers=a).json()["id"]
    cfg = {"name": "Bot", "instructions": "x", "model": "xai:m"}
    agent = f"{org}/agents/" + c.post(f"{org}/agents", json=cfg, headers=a).json()["id"]
    c.post(f"{agent}/publish", headers=a)
    c.put(f"{org}/providers/xai", json={"api_key": "secret-key-123"}, headers=a)
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(200, json={"choices": [{"message": {"content": "Paris"}}]}))
    suite = {"cases": [{"input": "Capital of France?", "expect": "paris"}, {"input": "Of Peru?", "expect": "lima"}]}
    r = c.post(f"{agent}/evaluations", json=suite, headers=a).json()
    assert (r["passed"], r["total"], r["version"]) == (1, 2, 1)
    assert c.get(f"{agent}/evaluations", headers=b).status_code == 404
    bad = {"email": "eval@example.com", "password": "wrong-password"}
    codes = [c.post(f"{API}/auth/login", json=bad).status_code for _ in range(12)]
    assert codes[0] == 401 and codes[-1] == 429
