"""OAuth 2.1 sign-in for MCP servers: discovery, dynamic client registration, PKCE, refresh."""
import base64, hashlib, json, os, secrets, time
from urllib.parse import urlencode, urlparse
import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from .db import Audit, McpServer, Session
from .deps import current_user, db, membership, save
from .security import cipher

router = APIRouter(prefix="/api/v1", tags=["MCP OAuth"])

def seal(data): return cipher().encrypt(json.dumps(data).encode()).decode()
def unseal(text): return json.loads(cipher().decrypt(text.encode()))

def fetch(method, url, **kw):
    """Every address comes from a remote server, so each one is checked."""
    from .mcp import check_url
    check_url(url)
    r = getattr(httpx, method)(url, timeout=15, **kw)
    if r.status_code not in (200, 201):
        raise ValueError(f"{urlparse(url).path} returned {r.status_code}")
    return r.json()

def well_known(base, name):
    p = urlparse(base)
    root = f"{p.scheme}://{p.netloc}/.well-known/{name}"
    for url in (root + p.path.rstrip("/"), root):
        try:
            return fetch("get", url)
        except ValueError:
            pass
    raise ValueError("This server does not publish OAuth details")

def redirect_uri():
    origin = os.getenv("WEB_ORIGIN", "").split(",")[0].rstrip("/")
    if not origin:
        raise ValueError("Set WEB_ORIGIN first")
    return origin + "/"

def token_request(flow, **fields):
    fields |= {"client_id": flow["client_id"], "resource": flow["resource"]}
    if flow.get("client_secret"):
        fields["client_secret"] = flow["client_secret"]
    d = fetch("post", flow["token_endpoint"], data=fields)
    flow |= {"access": d["access_token"], "refresh": d.get("refresh_token", flow.get("refresh")),
             "expires": time.time() + d.get("expires_in", 3600)}
    return flow

def access_token(server) -> str:
    flow = unseal(server.oauth)
    if "access" not in flow:
        raise ValueError("Sign in to this MCP server first")
    if flow["expires"] < time.time() + 60 and flow.get("refresh"):
        flow = token_request(flow, grant_type="refresh_token", refresh_token=flow["refresh"])
        server.oauth = seal(flow)
        with Session() as s:
            s.get(McpServer, server.id).oauth = server.oauth
            s.commit()
    return flow["access"]

@router.post("/organizations/{org_id}/mcp/{server_id}/oauth")
def start(org_id: str, server_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "mcp.manage")
    server = s.get(McpServer, server_id)
    if not server or server.org_id != org_id:
        raise HTTPException(404, "Server not found")
    try:
        resource = well_known(server.url, "oauth-protected-resource")
        issuer = resource["authorization_servers"][0]
        try:
            meta = well_known(issuer, "oauth-authorization-server")
        except ValueError:
            meta = well_known(issuer, "openid-configuration")
        client = fetch("post", meta["registration_endpoint"], json={
            "client_name": "AgentForge", "redirect_uris": [redirect_uri()], "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"]})
        verifier, nonce = secrets.token_urlsafe(48), secrets.token_urlsafe(24)
        flow = {"nonce": nonce, "verifier": verifier, "user": user.id, "client_id": client["client_id"],
                "client_secret": client.get("client_secret"), "token_endpoint": meta["token_endpoint"],
                "resource": resource.get("resource", server.url)}
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        query = {"response_type": "code", "client_id": client["client_id"], "redirect_uri": redirect_uri(),
                 "state": f"{server.id}.{nonce}", "code_challenge": challenge, "code_challenge_method": "S256",
                 "resource": flow["resource"]}
        if resource.get("scopes_supported"):
            query["scope"] = " ".join(resource["scopes_supported"])
        endpoint = meta["authorization_endpoint"]
        if urlparse(endpoint).scheme not in ("https", "http"):
            raise ValueError("Bad sign-in address")
    except (ValueError, KeyError, IndexError, httpx.HTTPError) as e:
        raise HTTPException(502, f"OAuth setup failed: {e}")
    server.oauth = seal(flow)
    save(s, server)
    return {"url": endpoint + ("&" if "?" in endpoint else "?") + urlencode(query)}

class Finish(BaseModel):
    code: str
    state: str

@router.post("/oauth/finish")
def finish(body: Finish, user=Depends(current_user), s=Depends(db)):
    """The web app calls this with the signed-in user, so a forwarded link cannot connect another account."""
    server_id, _, nonce = body.state.partition(".")
    server = s.get(McpServer, server_id)
    flow = unseal(server.oauth) if server and server.oauth else {}
    if not nonce or flow.get("nonce") != nonce or flow.get("user") != user.id:
        raise HTTPException(404, "Sign-in request not found")
    membership(s, server.org_id, user, "mcp.manage")
    try:
        flow = token_request(flow, grant_type="authorization_code", code=body.code,
                             code_verifier=flow["verifier"], redirect_uri=redirect_uri())
    except (ValueError, KeyError, httpx.HTTPError) as e:
        raise HTTPException(502, f"Sign-in failed: {e}")
    flow.pop("nonce")
    server.oauth = seal(flow)
    save(s, server, Audit(org_id=server.org_id, actor_id=user.id, action="mcp.signed_in"))
    return {"connected": server.name}
