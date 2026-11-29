"""
Kisan Voice — telephony webhook router.
POST /webhook/call — receives Exotel/Plivo missed-call events, triggers outbound callback.
"""
from __future__ import annotations

import logging
import time
from typing import Optional

from fastapi import APIRouter, Form, HTTPException, Request

from app.services import farmer_service, alert_service
from app.ws.event_bus import event_bus

router = APIRouter()
logger = logging.getLogger(__name__)

# In-memory throttle store: phone → last_call_epoch
_call_throttle: dict[str, float] = {}
THROTTLE_SECONDS = 60


def _is_throttled(phone: str) -> bool:
    last = _call_throttle.get(phone, 0)
    if time.time() - last < THROTTLE_SECONDS:
        return True
    _call_throttle[phone] = time.time()
    return False


@router.post("/call")
async def handle_call(
    request: Request,
    # Exotel format
    From: Optional[str] = Form(None),
    To: Optional[str] = Form(None),
    Direction: Optional[str] = Form(None),
    Status: Optional[str] = Form(None),
    CallSid: Optional[str] = Form(None),
    # Plivo format
    From_: Optional[str] = Form(None, alias="From"),
    CallStatus: Optional[str] = Form(None),
    CallUUID: Optional[str] = Form(None),
) -> dict:
    """
    Receives missed-call webhook from Exotel or Plivo.
    Triggers outbound callback to farmer.
    """
    # Normalise across providers
    farmer_phone = From or From_ or ""
    call_status = Status or CallStatus or ""
    call_id = CallSid or CallUUID or ""

    if not farmer_phone:
        logger.warning("Webhook received with no From number; ignoring")
        return {"accepted": False, "reason": "no_phone"}

    # Only react to missed/no-answer calls (not active calls)
    missed_statuses = {"completed", "no-answer", "busy", "not_answered", "ringing_timeout"}
    if call_status and call_status.lower() not in missed_statuses:
        logger.info("Ignoring call status=%s from %s", call_status, farmer_phone)
        return {"accepted": False, "reason": f"status_{call_status}"}

    # Throttle duplicate triggers from same farmer
    if _is_throttled(farmer_phone):
        logger.info("Throttled duplicate missed-call from %s", farmer_phone)
        return {"accepted": False, "reason": "throttled"}

    logger.info("Missed call from %s (status=%s, sid=%s)", farmer_phone, call_status, call_id)

    # Look up farmer profile
    profile_result = await farmer_service.get_profile(farmer_phone)
    farmer = profile_result.data

    # Emit call_started WS event
    await event_bus.broadcast(
        "call_started",
        {
            "mode": "inbound_missed",
            "farmer_phone": farmer_phone,
            "farmer_name": farmer.get("name") if farmer else None,
        },
    )

    # Queue outbound callback (async — don't block webhook response)
    import asyncio
    farmer_id = farmer.get("id") if farmer else None
    asyncio.create_task(
        alert_service.trigger_outbound_call(
            farmer_phone=farmer_phone,
            farmer_id=str(farmer_id) if farmer_id else None,
            reason="missed_call_callback",
        )
    )

    return {"accepted": True, "callback_queued": True, "farmer_known": bool(farmer)}
