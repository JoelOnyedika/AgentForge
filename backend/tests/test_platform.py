import os
import httpx
from app.worker import work_once
from test_tenancy import API, c, user

def test_embeddings_workspaces_and_jobs(monkeypatch):
    os.environ["ENCRYPTION_KEY"] = "t" * 40
    a, b = user("p@example.com"), user("p2@example.com")
    org = f"{API}/organizations/" + c.post(f"{API}/organizations", json={"name": "Pl", "slug": "pl"}, headers=a).json()["id"]
    cfg = {"name": "Bot", "instructions": "x", "model": "openai:m"}
    agent = f"{org}/agents/" + c.post(f"{org}/agents", json=cfg, headers=a).json()["id"]
    c.post(f"{agent}/publish", headers=a)
    c.put(f"{org}/providers/openai", json={"api_key": "secret-key-123"}, headers=a)

    def fake(url, headers, json, timeout):
        if url.endswith("/embeddings"):  # "money back" and "refund" point the same way
            return httpx.Response(200, json={"data": [{"embedding": ([1, 0] if ("Refund" in t or "money" in t) else [0, 1]) + [0] * 1534} for t in json["input"]]})
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
    monkeypatch.setattr(httpx, "post", fake)
    for name, text in (("refunds.md", "Refunds take 14 days."), ("hours.md", "Open from nine.")):
        c.post(f"{agent}/documents", json={"name": name, "text": text}, headers=a)
    r = c.post(f"{agent}/run", json={"message": "money back?"}, headers=a).json()
    assert "refunds.md" in r["sources"]  # found by meaning: no shared words

    w = c.post(f"{org}/workspaces", json={"name": "Support"}, headers=a).json()["id"]
    assert c.put(f"{agent}/workspace", json={"workspace_id": w}, headers=b).status_code == 404
    assert c.put(f"{agent}/workspace", json={"workspace_id": w}, headers=a).status_code == 204
    job = c.post(f"{agent}/jobs", json={"message": "later"}, headers=a).json()
    assert job["status"] == "queued"
    while work_once():
        pass
    done = c.get(f"{org}/jobs/{job['id']}", headers=a).json()
    assert (done["status"], done["result"]["output"]) == ("done", "ok")
    assert c.get(f"{org}/jobs/{job['id']}", headers=b).status_code == 404
