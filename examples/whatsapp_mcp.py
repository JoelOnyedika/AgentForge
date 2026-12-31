"""MCP server for the official WhatsApp Business Cloud API. Local use only: it has no authentication.
Set WHATSAPP_TOKEN, WHATSAPP_PHONE_ID and WHATSAPP_API_VERSION (all shown in your Meta app dashboard)."""
import os
import httpx
from mcp.server.fastmcp import FastMCP

server = FastMCP("whatsapp", port=9001)

@server.tool()
def send_whatsapp(to: str, text: str) -> str:
    """Send a WhatsApp text. `to` is the number with country code, digits only."""
    url = f"https://graph.facebook.com/{os.environ['WHATSAPP_API_VERSION']}/{os.environ['WHATSAPP_PHONE_ID']}/messages"
    r = httpx.post(url, headers={"Authorization": f"Bearer {os.environ['WHATSAPP_TOKEN']}"}, timeout=20,
                   json={"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text}})
    return "Sent" if r.status_code == 200 else f"Failed: HTTP {r.status_code}"

if __name__ == "__main__":
    server.run(transport="streamable-http")
