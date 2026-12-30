import os
import httpx
from app import keys
from test_tenancy import API, c, user

def test_api_keys_conversations_and_limit(monkeypatch):
    os.environ["ENCRYPTION_KEY"] = "t" * 40
    a = user("keys@example.com")
    org = f"{API}/organizations/" + c.post(f"{API}/organizations", json={"name": "Keys", "slug": "keys"}, headers=a).json()["id"]
    cfg = {"name": "Bot", "instructions": "x", "model": "groq:m"}
    agent = f"{org}/agents/" + c.post(f"{org}/agents", json=cfg, headers=a).json()["id"]
    c.post(f"{agent}/publish", headers=a)
    c.put(f"{org}/providers/groq", json={"api_key": "secret-key-123"}, headers=a)

    sent = []
    def fake(url, headers, json, timeout):
        sent.append(json["messages"])
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
    monkeypatch.setattr(httpx, "post", fake)

    key = c.post(f"{agent}/keys", json={"name": "site"}, headers=a).json()
    k = {"Authorization": "Bearer " + key["key"]}
    first = c.post(f"{API}/invoke", json={"message": "one"}, headers=k).json()
    again = {"message": "two", "conversation_id": first["conversation_id"]}
    c.post(f"{API}/invoke", json=again, headers=k)
    assert [m["content"] for m in sent[-1]] == ["x", "one", "ok", "two"]
    c.post(f"{agent}/run", json=again, headers=a)  # another caller must not see that history
    assert [m["content"] for m in sent[-1]] == ["x", "two"]

    assert c.get(f"{API}/me", headers=k).status_code == 401  # an API key is not a login
    monkeypatch.setattr(keys, "PER_MINUTE", 2)
    assert c.post(f"{API}/invoke", json=again, headers=k).status_code == 429
    assert c.delete(f"{org}/keys/{key['id']}", headers=a).status_code == 204
    assert c.post(f"{API}/invoke", json=again, headers=k).status_code == 401
