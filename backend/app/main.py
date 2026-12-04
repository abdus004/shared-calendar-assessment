"""FastAPI application entrypoint mounting the stateless /mcp server."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings, get_settings
from app.mcp_server.asgi import McpBearerAuthMiddleware, McpPathNormalizerMiddleware
from app.mcp_server.server import create_mcp_server, mcp as default_mcp
from app.routers.auth import create_auth_router
from app.routers.events import create_events_router
from app.security.browser_origin import BrowserOriginMiddleware
from app.security.mcp_keys import McpAuthServiceProtocol, MongoMcpAuthService


def create_app(
    settings: Settings | None = None,
    *,
    mcp_auth_service: McpAuthServiceProtocol | None = None,
) -> FastAPI:
    """Build the FastAPI app with /health and mounted /mcp Streamable HTTP endpoint."""
    cfg = settings or get_settings()
    auth_service = mcp_auth_service if mcp_auth_service is not None else MongoMcpAuthService(cfg)
    mcp_server = default_mcp if settings is None else create_mcp_server(cfg)
    mcp_http_app = mcp_server.streamable_http_app()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        auth_service.initialize()
        async with mcp_server.session_manager.run():
            yield

    application = FastAPI(title=cfg.app_name, lifespan=lifespan)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    application.include_router(create_auth_router(cfg))
    application.include_router(create_events_router(cfg))
    application.mount("/mcp", mcp_http_app)

    # Added LIFO: path normalization runs before MCP authentication.
    application.add_middleware(
        McpBearerAuthMiddleware,
        auth_service=auth_service,
        max_request_body_bytes=cfg.mcp_max_request_body_bytes,
    )
    application.add_middleware(McpPathNormalizerMiddleware)
    application.add_middleware(BrowserOriginMiddleware, frontend_origin=cfg.frontend_origin)
    return application


app = create_app()
