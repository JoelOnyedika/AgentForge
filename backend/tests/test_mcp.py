import os, socket, threading, time
import pytest, uvicorn
from mcp.server.fastmcp import FastMCP
from app import mcp
from app.db import Session
from test_tenancy import API, c, user

def test_real_server_discovery_approval_and_call(monkeypatch):
    os.environ["ENCRYPTION_KEY"] = "t" * 40
    with pytest.raises(ValueError):
        mcp.check_url("https://127.0.0.1/mcp")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    remote = FastMCP("demo")

    @remote.tool()
    def shout(text: str) -> str:
        """Uppercase the text"""
        return text.upper()

    server = uvicorn.Server(uvicorn.Config(remote.streamable_http_app(), port=port, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    monkeypatch.setenv("MCP_ALLOW_PRIVATE", "1")
    a, b = user("mcp@example.com"), user("mcpspy@example.com")
    org_id = c.post(f"{API}/organizations", json={"name": "Mcp", "slug": "mcp"}, headers=a).json()["id"]
    org = f"{API}/organizations/{org_id}"
    sid = c.post(f"{org}/mcp", json={"name": "demo", "url": f"http://127.0.0.1:{port}/mcp"}, headers=a).json()["id"]
    assert c.post(f"{org}/mcp/{sid}/discover", headers=b).status_code == 404
    assert c.post(f"{org}/mcp/{sid}/discover", headers=a).json() == {"found": 1}
    tool = c.get(f"{org}/mcp", headers=a).json()[0]["tools"][0]
    name = "mcp:" + tool["id"]
    with Session() as s:
        assert mcp.toolbox(s, org_id, [name]) == {}  # not approved yet
    c.put(f"{org}/mcp/tools/{tool['id']}", json={"approved": True}, headers=a)
    agent_id = "agent-for-test"
    with Session() as s:  # asks first by default: the call is only queued
        (_, ask), = mcp.toolbox(s, org_id, [name], agent_id).values()
    assert ask({"text": "queued"}).startswith("Not done yet")
    pending = c.get(f"{org}/actions", headers=a).json()[0]
    url = f"{org}/actions/{pending['id']}"
    assert pending["status"] == "pending" and c.post(url, json={"approved": True}, headers=b).status_code == 404
    assert c.post(url, json={"approved": True}, headers=a).json() == {"status": "approved", "result": "QUEUED"}
    assert c.post(url, json={"approved": True}, headers=a).status_code == 409
    c.put(f"{org}/mcp/tools/{tool['id']}", json={"approved": True, "confirm": False}, headers=a)
    with Session() as s:
        (_, run), = mcp.toolbox(s, org_id, [name]).values()
        assert mcp.toolbox(s, "another-org", [name]) == {}
    assert run({"text": "hi"}) == "HI"
    assert run({"text": 5}).startswith("Error")
    server.should_exit = True
