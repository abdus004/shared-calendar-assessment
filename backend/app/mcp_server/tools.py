"""MCP tool registrations (thin wrappers only; no business logic)."""

from mcp.server.fastmcp import Context, FastMCP

from app.security.mcp_keys import get_current_mcp_principal


def register_tools(mcp: FastMCP) -> None:
    """Register MCP tools on the given FastMCP server instance."""

    @mcp.tool()
    def ping() -> str:
        """Return 'pong' to verify MCP mount connectivity."""
        return "pong"

    @mcp.tool()
    def whoami(ctx: Context) -> dict[str, str]:
        """Return the identity resolved from the authenticated MCP credential."""
        del ctx  # FastMCP injects this context; identity is request-scoped middleware state.
        principal = get_current_mcp_principal()
        if principal is None:
            raise RuntimeError("authenticated MCP identity is unavailable")
        return {"user_id": str(principal.user_id), "email": principal.user_email}
