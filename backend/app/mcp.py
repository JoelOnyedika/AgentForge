"""MCP client (Streamable HTTP only), tool approval, and the toolbox a run may use."""
import asyncio, ipaddress, os, socket
from datetime import timedelta
from urllib.parse import urlparse
import httpx, jsonschema
from fastapi import APIRouter, Depends, HTTPException
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from . import tools as builtin
from .db import Action, Audit, McpServer, McpTool, Session
from .deps import current_user, db, membership, save
from .security import cipher
from .mcp_oauth import access_token

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["tools and MCP"])

def check_url(url):
    """Refuse private and local addresses. DNS rebinding is still possible."""
    if os.getenv("MCP_ALLOW_PRIVATE") == "1":  # local development and tests only
        return
    p = urlparse(url)
    try:
        ips = {i[4][0] for i in socket.getaddrinfo(p.hostname, p.port or 443)}
    except (OSError, TypeError, ValueError):
        raise ValueError("Cannot resolve that address")
    if p.scheme != "https" or not all(ipaddress.ip_address(ip).is_global for ip in ips):
        raise ValueError("MCP servers must be public https addresses")

def _client(headers=None, timeout=None, auth=None):
    return httpx.AsyncClient(headers=headers, timeout=timeout or 20, auth=auth, follow_redirects=False)

def session(server, work):
    check_url(server.url)
    headers = {"Authorization": "Bearer " + cipher().decrypt(server.secret.encode()).decode()} if server.secret else {}
    if server.oauth:
        headers = {"Authorization": "Bearer " + access_token(server)}
    async def go():
        async with streamablehttp_client(server.url, headers=headers, timeout=15, httpx_client_factory=_client) as (read, write, _):
            async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=15)) as s:
                await s.initialize()
                return await work(s)
    return asyncio.run(asyncio.wait_for(go(), 20))

def call_remote(server, name, schema, args):
    try:
        jsonschema.validate(args, schema)
        result = session(server, lambda s: s.call_tool(name, args))
        text = "\n".join(c.text for c in result.content if c.type == "text")[:4000]
        return ("Error: " if result.isError else "") + text
    except Exception as e:  # a remote failure becomes a tool error, never a crash
        return f"Error: MCP call failed ({type(e).__name__})"

def queue(org_id, agent_id, tool_id, name, schema, args):
    """Record the exact call for a person to approve. Nothing is sent yet."""
    try:
        jsonschema.validate(args, schema)
    except jsonschema.ValidationError:
        return "Error: invalid arguments"
    with Session() as s:
        s.add(Action(org_id=org_id, agent_id=agent_id, tool_id=tool_id, tool=name, arguments=args))
        s.commit()
    return "Not done yet: this action is waiting for a person to approve it. Tell the user that."

def toolbox(s, org_id, names, agent_id=""):
    """{name shown to the model: (schema, function)} for tools that are still allowed."""
    box = builtin.box([n for n in names if n in builtin.TOOLS])
    ids = [n[4:] for n in names if n.startswith("mcp:")]
    for t in s.scalars(select(McpTool).where(McpTool.org_id == org_id, McpTool.id.in_(ids), McpTool.approved)):
        server = s.get(McpServer, t.server_id)
        alias = "mcp_" + t.id.replace("-", "")[:12]
        schema = {"name": alias, "description": f"{t.name}: {t.description}"[:1000], "parameters": t.input_schema}
        if t.confirm:
            box[alias] = (schema, lambda args, i=t.id, n=t.name, sc=t.input_schema: queue(org_id, agent_id, i, n, sc, args))
        else:
            box[alias] = (schema, lambda args, srv=server, n=t.name, sc=t.input_schema: call_remote(srv, n, sc, args))
    return box

def available(s, org_id):
    rows = s.scalars(select(McpTool).where(McpTool.org_id == org_id, McpTool.approved))
    return [{"id": n, "label": n} for n in builtin.TOOLS] + [{"id": "mcp:" + t.id, "label": t.name + " (MCP)"} for t in rows]

class NewServer(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    url: str = Field(max_length=500)
    token: str = Field("", max_length=1000)

class Approval(BaseModel):
    approved: bool
    confirm: bool | None = None

@router.get("/tools")
def tools(org_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "agent.read")
    return available(s, org_id)

@router.get("/mcp")
def servers(org_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "mcp.manage")
    return [{"id": v.id, "name": v.name, "url": v.url, "tools": [
        {"id": t.id, "name": t.name, "description": t.description, "approved": t.approved, "confirm": t.confirm}
        for t in s.scalars(select(McpTool).where(McpTool.server_id == v.id))]}
        for v in s.scalars(select(McpServer).where(McpServer.org_id == org_id))]

@router.post("/mcp", status_code=201)
def add(org_id: str, body: NewServer, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "mcp.manage")
    try:
        check_url(body.url)
    except ValueError as e:
        raise HTTPException(422, str(e))
    secret = cipher().encrypt(body.token.encode()).decode() if body.token else ""
    v = McpServer(org_id=org_id, name=body.name, url=body.url, secret=secret)
    save(s, v, Audit(org_id=org_id, actor_id=user.id, action="mcp.added"), conflict="Name taken")
    return {"id": v.id}

@router.post("/mcp/{server_id}/discover")
def discover(org_id: str, server_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "mcp.manage")
    v = s.scalar(select(McpServer).where(McpServer.org_id == org_id, McpServer.id == server_id))
    if not v:
        raise HTTPException(404, "Server not found")
    try:
        found = session(v, lambda c: c.list_tools()).tools[:50]
    except Exception as e:
        raise HTTPException(502, f"Could not connect to the MCP server ({type(e).__name__})")
    known = {t.name: t for t in s.scalars(select(McpTool).where(McpTool.server_id == v.id))}
    rows = []
    for f in found:
        t = known.get(f.name) or McpTool(org_id=org_id, server_id=v.id, name=f.name, approved=False)
        description = (f.description or "")[:1000]
        if (t.description, t.input_schema) != (description, f.inputSchema):
            t.approved = False  # a changed definition must be reviewed again
        t.description, t.input_schema = description, f.inputSchema
        rows.append(t)
    save(s, *rows)
    return {"found": len(rows)}

@router.put("/mcp/tools/{tool_id}")
def approve(org_id: str, tool_id: str, body: Approval, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "mcp.manage")
    t = s.scalar(select(McpTool).where(McpTool.org_id == org_id, McpTool.id == tool_id))
    if not t:
        raise HTTPException(404, "Tool not found")
    t.approved = body.approved
    if body.confirm is not None:
        t.confirm = body.confirm
    save(s, t, Audit(org_id=org_id, actor_id=user.id, action="mcp.tool_approval_changed"))
    return {"approved": t.approved}

@router.get("/actions")
def actions(org_id: str, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "mcp.manage")
    q = select(Action).where(Action.org_id == org_id).order_by(Action.created_at.desc()).limit(30)
    return [{k: getattr(a, k) for k in ("id", "tool", "arguments", "status", "result")} for a in s.scalars(q)]

@router.post("/actions/{action_id}")
def decide(org_id: str, action_id: str, body: Approval, user=Depends(current_user), s=Depends(db)):
    membership(s, org_id, user, "mcp.manage")
    status = "approved" if body.approved else "rejected"
    claimed = s.execute(update(Action).where(Action.org_id == org_id, Action.id == action_id, Action.status == "pending").values(status=status))
    if claimed.rowcount != 1:  # also stops two people running it twice
        raise HTTPException(409, "Already decided or not found")
    save(s, Audit(org_id=org_id, actor_id=user.id, action=f"tool_action.{status}"))
    a = s.get(Action, action_id)
    if body.approved:
        t = s.get(McpTool, a.tool_id)
        a.result = call_remote(s.get(McpServer, t.server_id), t.name, t.input_schema, a.arguments) if t.approved else "Error: tool no longer approved"
        save(s, a)
    return {"status": a.status, "result": a.result}
