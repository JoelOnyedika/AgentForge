from test_tenancy import API, c, user

def test_agent_runs_with_no_credentials(monkeypatch):
    monkeypatch.delenv("ENCRYPTION_KEY", raising=False)
    a = user("mock@example.com")
    org = f"{API}/organizations/" + c.post(f"{API}/organizations", json={"name": "Mk", "slug": "mk"}, headers=a).json()["id"]
    cfg = {"name": "Bot", "instructions": "x", "model": "mock:echo"}
    agent = f"{org}/agents/" + c.post(f"{org}/agents", json=cfg, headers=a).json()["id"]
    c.post(f"{agent}/publish", headers=a)
    r = c.post(f"{agent}/run", json={"message": "hi"}, headers=a).json()
    assert (r["status"], r["output"]) == ("completed", "Mock reply to: hi")
    assert "Mock reply to: hi" in c.post(f"{agent}/stream", json={"message": "hi"}, headers=a).text
