from urllib.parse import parse_qs, urlparse
import httpx
from test_tenancy import API, c, user

def test_oauth_sign_in(monkeypatch):
    for k, v in {"ENCRYPTION_KEY": "t" * 40, "MCP_ALLOW_PRIVATE": "1", "WEB_ORIGIN": "http://localhost:5500"}.items():
        monkeypatch.setenv(k, v)
    auth = "https://auth.example"
    def get(url, **kw):
        if "protected-resource" in url:
            return httpx.Response(200, json={"authorization_servers": [auth]})
        return httpx.Response(200, json={"authorization_endpoint": auth + "/authorize", "token_endpoint": auth + "/token",
                                         "registration_endpoint": auth + "/register"})
    def post(url, **kw):
        if url.endswith("/register"):
            return httpx.Response(201, json={"client_id": "abc"})
        assert kw["data"]["code_verifier"]
        return httpx.Response(200, json={"access_token": "tok", "expires_in": 60})
    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(httpx, "post", post)
    a, b = user("oauth@example.com"), user("oauth2@example.com")
    org = f"{API}/organizations/" + c.post(f"{API}/organizations", json={"name": "Oa", "slug": "oa"}, headers=a).json()["id"]
    sid = c.post(f"{org}/mcp", json={"name": "s", "url": "https://mcp.example/mcp"}, headers=a).json()["id"]
    assert c.post(f"{org}/mcp/{sid}/oauth", headers=b).status_code == 404
    url = c.post(f"{org}/mcp/{sid}/oauth", headers=a).json()["url"]
    q = parse_qs(urlparse(url).query)
    assert q["code_challenge_method"] == ["S256"]
    body = {"code": "xyz", "state": q["state"][0]}
    assert c.post(f"{API}/oauth/finish", json=body, headers=b).status_code == 404  # someone else's sign-in
    assert c.post(f"{API}/oauth/finish", json=body, headers=a).json() == {"connected": "s"}
    assert c.post(f"{API}/oauth/finish", json=body, headers=a).status_code == 404  # single use
