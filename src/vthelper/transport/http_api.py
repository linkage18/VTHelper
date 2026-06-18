"""HTTP REST API for VTHelper."""

from fastapi import APIRouter


def create_router(app):
    """Create FastAPI router with VTHelper endpoints."""
    router = APIRouter(prefix="/api")

    @router.get("/status")
    async def get_status():
        return app.status

    @router.post("/chat")
    async def chat(body: dict):
        text = body.get("text", "")
        reply = await app.chat(text)
        return {"reply": reply}

    @router.post("/tool/execute")
    async def execute_tool(body: dict):
        name = body.get("tool", "")
        args = body.get("args", {})
        result = await app.execute_tool(name, args)
        return {"result": result}

    @router.get("/tools")
    async def list_tools():
        return {"tools": app.tools.list() if app.tools else []}

    return router
