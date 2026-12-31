"""A small MCP server you can edit. Run: python examples/mcp_server.py
Then connect http://127.0.0.1:9000/mcp (start the API with MCP_ALLOW_PRIVATE=1)."""
from mcp.server.fastmcp import FastMCP

server = FastMCP("demo-shop", port=9000)
ORDERS = {"1001": "shipped, arriving Friday", "1002": "waiting for payment"}

@server.tool()
def order_status(order_id: str) -> str:
    """Look up the status of a shop order by its number."""
    return ORDERS.get(order_id, "No such order")

if __name__ == "__main__":
    server.run(transport="streamable-http")
