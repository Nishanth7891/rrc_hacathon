"""
Kisan Voice — memory tool wrappers.
Thin wrappers around farmer_service that emit WS events on every call.
"""
from __future__ import annotations

from app.models.farmer import ToolResult
from app.services import farmer_service
from app.ws.event_bus import event_bus


async def get_profile(phone: str) -> ToolResult:
    """Get farmer profile by phone number."""
    result = await farmer_service.get_profile(phone)
    await event_bus.broadcast(
        "tool_called",
        {
            "tool": "get_profile",
            "params": {"phone": phone},
            "source": result.source,
            "as_of": result.as_of,
            "result": result.data,
            "ok": result.ok,
        },
    )
    return result


async def save_profile(phone: str, fields: dict) -> ToolResult:
    """Upsert farmer profile fields."""
    result = await farmer_service.save_profile(phone, fields)
    await event_bus.broadcast(
        "tool_called",
        {
            "tool": "save_profile",
            "params": {"phone": phone, "fields": list(fields.keys())},
            "source": result.source,
            "as_of": result.as_of,
            "result": result.data,
            "ok": result.ok,
        },
    )
    return result
