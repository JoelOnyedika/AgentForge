import os
import httpx
from test_tenancy import API, c, user

def test_run_with_encrypted_key(monkeypatch):
    os.environ["ENCRYPTION_KEY"] = "t" * 40
    a, b = user("run@example.com"), user("spy@example.com")
    org = f"{API}/organizations/" + c.post(f"{API}/organizations", json={"name": "Run", "slug": "run"}, headers=a).json()["id"]
    cfg = {"name": "Bot", "instructions": "be brief", "model": "groq:some-model"}
    agent = f"{org}/agents/" + c.post(f"{org}/agents", json=cfg, headers=a).json()["id"]
    say = lambda who=a: c.post(f"{agent}/run", json={"message": "hi"}, headers=who)

    assert say().status_code == 409  # not published
    c.post(f"{agent}/publish", headers=a)
    assert say().status_code == 409  # no key
    assert c.put(f"{org}/providers/groq", json={"api_key": "secret-key-123"}, headers=b).status_code == 404
    assert c.put(f"{org}/providers/groq", json={"api_key": "secret-key-123"}, headers=a).status_code == 204

    from app.db import Credential, Session
    with Session() as s:
        assert all("secret-key-123" not in x.secret for x in s.query(Credential))

    reply = {"choices": [{"message": {"content": "hello"}}], "usage": {"prompt_tokens": 3, "completion_tokens": 1}}
    def fake(url, headers, json, timeout):
        assert url.startswith("https://api.groq.com") and headers["Authorization"] == "Bearer secret-key-123"
        assert json["messages"][0]["content"] == "be brief"
        return httpx.Response(200, json=reply)
    monkeypatch.setattr(httpx, "post", fake)
    r = say().json()
    assert (r["status"], r["output"], r["input_tokens"]) == ("completed", "hello", 3)

    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(401, text="secret-key-123"))
    r = say().json()
    assert r["status"] == "failed" and "secret" not in r["error"]
    assert say(b).status_code == 404
    assert c.get(f"{agent}/runs", headers=b).status_code == 404
    assert len(c.get(f"{agent}/runs", headers=a).json()) == 2
