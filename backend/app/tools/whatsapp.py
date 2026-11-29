"""
Kisan Voice — WhatsApp delivery tool.
Sends PDFs via WhatsApp Business API.
Fallback: stores URL on dashboard if WhatsApp fails.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from app.config import get_settings
from app.models.farmer import ToolResult
from app.ws.event_bus import event_bus

logger = logging.getLogger(__name__)


async def send_whatsapp(phone: str, file_path: str) -> ToolResult:
    """
    Send a PDF file via WhatsApp Business API.
    Falls back to dashboard URL if delivery fails.
    """
    settings = get_settings()
    now_str = datetime.now(timezone.utc).isoformat()
    file_name = Path(file_path).name

    if not Path(file_path).exists():
        return ToolResult(
            ok=False,
            data={"error": f"File not found: {file_path}"},
            source="WhatsApp Business API",
            as_of=now_str,
        )

    # Try WhatsApp delivery
    if settings.has_whatsapp:
        try:
            result = await _send_via_whatsapp_api(phone, file_path, settings)
            await _emit_event("whatsapp", result, file_name)
            return ToolResult(ok=True, data=result, source="WhatsApp Business API", as_of=now_str)
        except Exception as exc:
            logger.warning("WhatsApp delivery failed: %s — using dashboard fallback", exc)

    # Fallback: expose via dashboard
    fallback_url = f"/pdf/{file_name}"
    result_data = {
        "delivered": True,
        "method": "dashboard",
        "dashboard_url": fallback_url,
        "filename": file_name,
        "note": "WhatsApp unavailable — PDF viewable on dashboard",
    }
    await _emit_event("dashboard", result_data, file_name)
    return ToolResult(ok=True, data=result_data, source="dashboard fallback", as_of=now_str)


async def _send_via_whatsapp_api(phone: str, file_path: str, settings) -> dict[str, Any]:
    """Upload file to WhatsApp and send document message."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        # Step 1: Upload media
        with open(file_path, "rb") as f:
            upload_resp = await client.post(
                f"{settings.WHATSAPP_API_URL}/media",
                headers={
                    "Authorization": f"Bearer {settings.WHATSAPP_API_TOKEN}",
                },
                files={"file": (Path(file_path).name, f, "application/pdf")},
                data={"messaging_product": "whatsapp", "type": "application/pdf"},
            )
            upload_resp.raise_for_status()
            media_id = upload_resp.json()["id"]

        # Step 2: Send document message
        send_resp = await client.post(
            f"{settings.WHATSAPP_API_URL}/messages",
            headers={
                "Authorization": f"Bearer {settings.WHATSAPP_API_TOKEN}",
                "Content-Type": "application/json",
            },
            json={
                "messaging_product": "whatsapp",
                "to": phone.lstrip("+"),
                "type": "document",
                "document": {
                    "id": media_id,
                    "caption": "Your scheme application checklist from Kisan Voice 🌾",
                    "filename": Path(file_path).name,
                },
            },
        )
        send_resp.raise_for_status()
        return {
            "delivered": True,
            "method": "whatsapp",
            "message_id": send_resp.json().get("messages", [{}])[0].get("id", ""),
        }


async def _emit_event(method: str, result: dict, filename: str) -> None:
    await event_bus.broadcast(
        "tool_called",
        {
            "tool": "send_whatsapp",
            "params": {"method": method, "filename": filename},
            "source": "WhatsApp Business API" if method == "whatsapp" else "dashboard",
            "as_of": datetime.now(timezone.utc).isoformat(),
            "result": result,
            "ok": True,
        },
    )
