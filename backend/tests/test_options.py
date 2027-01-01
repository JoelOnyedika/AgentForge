import os
import httpx
from test_tenancy import API, c, user

def test_grading_sharing_key_scope_and_profile(monkeypatch):
    os.environ["ENCRYPTION_KEY"] = "t" * 40
    a = user("opt@example.com")
    org = f"{API}/organizations/" + c.post(f"{API}/organizations", json={"name": "Op", "slug": "op"}, headers=a).json()["id"]
    c.put(f"{org}/providers/groq", json={"api_key": "secret-key-123"}, headers=a)
    def make(name):
        cfg = {"name": name, "instructions": "x", "model": "groq:m", "tools": ["calculator"]}
        url = f"{org}/agents/" + c.post(f"{org}/agents", json=cfg, headers=a).json()["id"]
        c.post(f"{url}/publish", headers=a)
        return url
    one, two = make("One"), make("Two")
    sent = []
    def fake(url, headers, json, timeout):
        sent.append(json)
        grading = "grade" in json["messages"][0]["content"]
        return httpx.Response(200, json={"choices": [{"message": {"content": "PASS" if grading else "hi there"}}]})
    monkeypatch.setattr(httpx, "post", fake)

    r = c.post(f"{one}/evaluations", json={"judge": True, "cases": [{"input": "greet", "expect": "is friendly"}]}, headers=a).json()
    assert r["passed"] == 1
    c.post(f"{one}/documents", json={"name": "all.md", "text": "Holiday policy", "shared": True}, headers=a)
    assert c.post(f"{two}/run", json={"message": "holiday policy?"}, headers=a).json()["sources"] == ["all.md"]
    key = c.post(f"{one}/keys", json={"name": "k", "allow_tools": False}, headers=a).json()["key"]
    sent.clear()
    assert c.post(f"{API}/invoke", json={"message": "x"}, headers={"Authorization": "Bearer " + key}).status_code == 200
    assert "tools" not in sent[-1]
    assert c.patch(f"{API}/me", json={"name": "Joel"}, headers=a).status_code == 204
    assert c.get(f"{API}/me", headers=a).json()["name"] == "Joel"
