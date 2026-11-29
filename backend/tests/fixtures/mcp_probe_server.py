"""A tiny MCP server for tests: two tools, over stdio."""
try:
    from mcp.server.mcpserver import MCPServer as Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as Server

app = Server("probe")


@app.tool()
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b


@app.tool()
def fail_loudly(why: str) -> str:
    """Always fails."""
    raise RuntimeError(f"failed because {why}")


if __name__ == "__main__":
    app.run()
