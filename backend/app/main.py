"""FastAPI application entrypoint mounting the stateless /mcp server."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings, get_settings
from app.mcp_server.asgi import McpPathNormalizerMiddleware, TempMcpBearerAuthMiddleware
from app.mcp_server.server import create_mcp_server, mcp as default_mcp


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI app with /health and mounted /mcp Streamable HTTP endpoint."""
    cfg = settings or get_settings()
    mcp_server = default_mcp if settings is None else create_mcp_server(cfg)
    mcp_http_app = mcp_server.streamable_http_app()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with mcp_server.session_manager.run():
            yield

    application = FastAPI(title=cfg.app_name, lifespan=lifespan)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    application.mount("/mcp", mcp_http_app)

    # Added LIFO: McpPathNormalizerMiddleware runs outermost, before TempMcpBearerAuthMiddleware.
    application.add_middleware(TempMcpBearerAuthMiddleware)
    application.add_middleware(McpPathNormalizerMiddleware)
    return application


app = create_app()
