from fastapi import APIRouter

from app.agents.tool_registry import public_tool_registry

router = APIRouter()


@router.get("/tool-registry")
def get_tool_registry():
    """Agents, tools, and phase map for pipeline UI (SOW generation journey)."""
    return public_tool_registry()
