import base64, os, time
import httpx
from test_tenancy import API, c, user

def make_pdf(text):
    stream = f"BT /F1 12 Tf 10 100 Td ({text}) Tj ET"
    objects = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
               "<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
               f"<</Length {len(stream)}>>stream\n{stream}\nendstream", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, offsets = "%PDF-1.4\n", []
    for n, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj{body}endobj\n"
    start = len(out)
    out += "xref\n0 6\n0000000000 65535 f \n" + "".join(f"{o:010d} 00000 n \n" for o in offsets)
    return (out + f"trailer<</Size 6/Root 1 0 R>>\nstartxref\n{start}\n%%EOF").encode()

def test_history_pdf_expiry_sets_and_usage(monkeypatch):
    os.environ["ENCRYPTION_KEY"] = "t" * 40
    a, b = user("x@example.com"), user("xspy@example.com")
    org = f"{API}/organizations/" + c.post(f"{API}/organizations", json={"name": "Ex", "slug": "ex"}, headers=a).json()["id"]
    cfg = {"name": "Bot", "instructions": "x", "model": "groq:m"}
    agent = f"{org}/agents/" + c.post(f"{org}/agents", json=cfg, headers=a).json()["id"]
    c.post(f"{agent}/publish", headers=a)
    c.put(f"{org}/providers/groq", json={"api_key": "secret-key-123"}, headers=a)
    replies = iter([503, 200])
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(next(replies), json={"choices": [{"message": {"content": "ok"}}]}))
    r = c.post(f"{agent}/run", json={"message": "hello"}, headers=a).json()
    assert r["status"] == "completed"  # retried once
    cid = r["conversation_id"]
    assert c.get(f"{agent}/conversations", headers=a).json() == [{"id": cid, "title": "hello"}]
    assert c.get(f"{agent}/conversations/{cid}", headers=b).status_code == 404
    assert c.get(f"{org}/usage", headers=a).json()[0]["runs"] == 1

    pdf = make_pdf("Refunds take fourteen days")
    body = {"name": "p.pdf", "data": base64.b64encode(pdf).decode()}
    assert c.post(f"{agent}/documents/pdf", json=body, headers=a).status_code == 201
    assert c.post(f"{agent}/documents/pdf", json={**body, "data": "bm90IGEgcGRm"}, headers=a).status_code == 422

    key = c.post(f"{agent}/keys", json={"name": "k", "expires_days": 1}, headers=a).json()["key"]
    later = time.time() + 2 * 86400
    monkeypatch.setattr(time, "time", lambda: later)
    assert c.post(f"{API}/invoke", json={"message": "x"}, headers={"Authorization": "Bearer " + key}).status_code == 401
    monkeypatch.undo()
    suite = {"name": "smoke", "cases": [{"input": "q", "expect": "a"}]}
    assert c.put(f"{agent}/evaluations/sets", json=suite, headers=b).status_code == 404
    assert c.put(f"{agent}/evaluations/sets", json=suite, headers=a).status_code == 200
    assert c.get(f"{agent}/evaluations/sets", headers=a).json()[0]["cases"] == suite["cases"]
