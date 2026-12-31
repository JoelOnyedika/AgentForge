import json, os
from contextlib import contextmanager
import httpx
from test_tenancy import API, c, user

def test_stream_saves_run_and_transfer_owner(monkeypatch):
    os.environ["ENCRYPTION_KEY"] = "t" * 40
    a, b = user("s@example.com"), user("s2@example.com")
    org = f"{API}/organizations/" + c.post(f"{API}/organizations", json={"name": "St", "slug": "st"}, headers=a).json()["id"]
    cfg = {"name": "Bot", "instructions": "x", "model": "groq:m"}
    agent = f"{org}/agents/" + c.post(f"{org}/agents", json=cfg, headers=a).json()["id"]
    c.post(f"{agent}/publish", headers=a)
    c.put(f"{org}/providers/groq", json={"api_key": "secret-key-123"}, headers=a)
    sse = "".join(f'data: {json.dumps({"choices": [{"delta": {"content": t}}]})}\n\n' for t in ("Hel", "lo")) + "data: [DONE]\n\n"

    @contextmanager
    def fake(*args, **kwargs):
        yield httpx.Response(200, content=sse.encode())
    monkeypatch.setattr(httpx, "stream", fake)
    events = [json.loads(x[6:]) for x in c.post(f"{agent}/stream", json={"message": "hi"}, headers=a).text.split("\n\n") if x]
    assert [e["delta"] for e in events if "delta" in e] == ["Hel", "lo"]
    assert (events[-1]["done"]["status"], events[-1]["done"]["output"]) == ("completed", "Hello")
    assert c.post(f"{org}/runs/{events[0]['run_id']}/cancel", headers=b).status_code == 404

    invite = c.post(f"{org}/invitations", json={"email": "s2@example.com"}, headers=a).json()
    c.post(f"{API}/invitations/accept", json=invite, headers=b)
    other = next(m["id"] for m in c.get(f"{org}/members", headers=a).json() if m["email"] == "s2@example.com")
    assert c.post(f"{org}/owner", json={"user_id": other}, headers=b).status_code == 403
    assert c.post(f"{org}/owner", json={"user_id": other}, headers=a).status_code == 204
    assert c.get(f"{API}/me", headers=b).json()["organizations"][0]["role"] == "owner"
