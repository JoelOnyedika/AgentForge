import os
import httpx
from test_tenancy import API, c, user

def test_retrieval_is_scoped_and_deletable(monkeypatch):
    os.environ["ENCRYPTION_KEY"] = "t" * 40
    a, b = user("docs@example.com"), user("docspy@example.com")
    org = f"{API}/organizations/" + c.post(f"{API}/organizations", json={"name": "Docs", "slug": "docs"}, headers=a).json()["id"]
    cfg = {"name": "Bot", "instructions": "x", "model": "groq:m"}
    agent = f"{org}/agents/" + c.post(f"{org}/agents", json=cfg, headers=a).json()["id"]
    c.post(f"{agent}/publish", headers=a)
    c.put(f"{org}/providers/groq", json={"api_key": "secret-key-123"}, headers=a)
    seen = []
    def fake(url, headers, json, timeout):
        seen.append(json["messages"][0]["content"])
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
    monkeypatch.setattr(httpx, "post", fake)

    body = {"name": "policy.md", "text": "Refunds are accepted within fourteen days."}
    assert c.post(f"{agent}/documents", json=body, headers=b).status_code == 404
    doc = c.post(f"{agent}/documents", json=body, headers=a).json()["id"]
    ask = {"message": "When are refunds accepted?"}
    assert c.post(f"{agent}/run", json=ask, headers=a).json()["sources"] == ["policy.md"]
    assert "fourteen days" in seen[-1]
    assert c.get(f"{agent}/documents", headers=b).status_code == 404
    assert c.delete(f"{agent}/documents/{doc}", headers=a).status_code == 204
    assert c.post(f"{agent}/run", json=ask, headers=a).json()["sources"] == []
    assert "fourteen days" not in seen[-1]
