"""MCP tool registrations (thin wrappers only; no business logic)."""

from mcp.server.fastmcp import FastMCP


def register_tools(mcp: FastMCP) -> None:
    """Register MCP tools on the given FastMCP server instance."""

    @mcp.tool()
    def ping() -> str:
        """Return 'pong' to verify MCP mount connectivity."""
        return "pong"
