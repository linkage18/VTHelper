"""
VTHelper Server Entry Point
============================
完整的 WebSocket + HTTP API 服务器。
启动后可通过 Electron 桌面端或 REST API 接入。
"""

import sys
import os
import asyncio
import uvicorn
from pathlib import Path
from loguru import logger

sys.path.insert(0, str(Path(__file__).parent / "src"))

from vthelper import VTHelper
from vthelper.transport.http_api import create_router


def run():
    logger.info("VTHelper Server starting...")

    # 1. Initialize VTHelper core
    app = VTHelper("conf.yaml")
    asyncio.run(app.start())
    logger.info("VTHelper core started")

    # 2. Inject VTHelper into the existing WebSocket server
    #    so the frontend can use the new tool/permission system
    from open_llm_vtuber.server import WebSocketServer
    from open_llm_vtuber.config_manager import read_yaml, validate_config

    config = validate_config(read_yaml("conf.yaml"))
    server_config = config.system_config

    ws_server = WebSocketServer(config=config)
    asyncio.run(ws_server.initialize())
    logger.info("WebSocket server initialized")

    # Inject VTHelper components into the server's default context
    if hasattr(ws_server.default_context_cache, 'tool_registry'):
        ws_server.default_context_cache.tool_registry = app.tools
    if hasattr(ws_server.default_context_cache, 'permission'):
        ws_server.default_context_cache.permission = app.permission
    if hasattr(ws_server.default_context_cache, 'memory_store'):
        ws_server.default_context_cache.memory_store = app.memory
    if hasattr(ws_server.default_context_cache, 'tool_executor'):
        if ws_server.default_context_cache.tool_executor:
            ws_server.default_context_cache.tool_executor._permission = app.permission

    # 3. Add REST API routes
    router = create_router(app)
    ws_server.app.include_router(router)

    logger.info(f"VTHelper Server ready on {server_config.host}:{server_config.port}")
    uvicorn.run(
        app=ws_server.app,
        host=server_config.host,
        port=server_config.port,
        log_level="info",
    )


if __name__ == "__main__":
    run()
