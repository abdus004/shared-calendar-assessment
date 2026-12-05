"""FastMCP server configuration for stateless Streamable HTTP mounting."""

from collections.abc import Callable
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from app.config import Settings, get_settings
from app.mcp_server.tools import register_tools


def build_transport_security(allowed_hosts: list[str]) -> TransportSecuritySettings:
    """Build DNS-rebinding transport security settings from MCP_ALLOWED_HOSTS."""
    if not allowed_hosts:
        return TransportSecuritySettings(enable_dns_rebinding_protection=False)

    allowed_origins: list[str] = []
    for host in allowed_hosts:
        allowed_origins.append(f"https://{host}")
        allowed_origins.append(f"http://{host}")

    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=allowed_origins,
    )


def create_mcp_server(
    settings: Settings | None = None,
    *,
    backend_app_provider: Callable[[], Any] | None = None,
) -> FastMCP:
    """Create and configure the stateless FastMCP server."""
    cfg = settings or get_settings()
    allowed_hosts = cfg.validate_mcp_host_config()
    server = FastMCP(
        name="shared-calendar",
        stateless_http=True,
        json_response=True,
        streamable_http_path="/",
        transport_security=build_transport_security(allowed_hosts),
    )
    register_tools(server, cfg, backend_app_provider)
    return server


mcp = create_mcp_server()
