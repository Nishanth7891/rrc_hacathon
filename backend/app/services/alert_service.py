"""
Kisan Voice — alert service.
schedule_alert(): register proactive alert conditions.
trigger_outbound_call(): initiate Plivo outbound call to farmer.
simulate_price_jump(): demo trigger.
check_and_trigger_alerts(): cron job to evaluate all alerts.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional

import httpx

from app.config import get_settings
from app.database import get_db
from app.models.farmer import ToolResult
from app.ws.event_bus import event_bus

logger = logging.getLogger(__name__)


async def schedule_alert(farmer_id: str, condition: dict[str, Any]) -> ToolResult:
    """Register a proactive alert condition for a farmer."""
    now_str = datetime.now(timezone.utc).isoformat()
    try:
        db = await get_db()
        resp = await db.table("alerts").insert({
            "farmer_id": str(farmer_id),
            "type": condition.get("type", "price_jump"),
            "condition_json": condition,
        }).execute()
        record = resp.data[0] if resp.data else {}
        return ToolResult(ok=True, data=record, source="supabase:alerts", as_of=now_str)
    except Exception as exc:
        logger.exception("schedule_alert failed")
        return ToolResult(ok=False, data=str(exc), source="supabase:alerts", as_of=now_str)


async def trigger_outbound_call(
    farmer_phone: str,
    farmer_id: Optional[str] = None,
    reason: str = "proactive_alert",
) -> None:
    """
    Initiate an outbound call to the farmer via Plivo.
    If Plivo is not configured, emits a WS event only (demo mode).
    """
    settings = get_settings()
    logger.info("Triggering outbound call to %s (reason=%s)", farmer_phone, reason)

    # Emit WS alert event
    await event_bus.broadcast(
        "alert_triggered",
        {
            "farmer_id": farmer_id,
            "farmer_phone": farmer_phone,
            "reason": reason,
            "outbound_call_initiated": settings.has_plivo,
        },
    )

    if not settings.has_plivo:
        logger.info("Plivo not configured — simulating outbound call (WS event only)")
        return

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"https://api.plivo.com/v1/Account/{settings.PLIVO_AUTH_ID}/Call/",
                auth=(settings.PLIVO_AUTH_ID, settings.PLIVO_AUTH_TOKEN),
                json={
                    "from": settings.PLIVO_CALLER_ID,
                    "to": farmer_phone,
                    "answer_url": f"{settings.FRONTEND_URL}/voice/answer",
                    "answer_method": "POST",
                    "hangup_url": f"{settings.FRONTEND_URL}/voice/hangup",
                    "ring_timeout": 45,
                },
            )
            resp.raise_for_status()
            call_uuid = resp.json().get("request_uuid", "")
            logger.info("Plivo outbound call initiated: %s → %s", call_uuid, farmer_phone)
    except Exception as exc:
        logger.error("Plivo outbound call failed for %s: %s", farmer_phone, exc)


async def simulate_price_jump(
    farmer_phone: str,
    commodity: str = "onion",
    price_jump_pct: float = 15.0,
) -> None:
    """Demo: simulate a price jump alert and trigger outbound call."""
    logger.info("Simulating price jump: %s, %s, +%s%%", farmer_phone, commodity, price_jump_pct)

    # Look up farmer
    db = await get_db()
    farmer_resp = (
        await db.table("farmers")
        .select("id, name")
        .eq("phone", farmer_phone)
        .maybe_single()
        .execute()
    )
    farmer = farmer_resp.data or {}

    # Emit alert event to dashboard
    await event_bus.broadcast(
        "alert_triggered",
        {
            "farmer_id": farmer.get("id"),
            "farmer_name": farmer.get("name", farmer_phone),
            "type": "price_jump",
            "condition": {
                "commodity": commodity,
                "threshold_pct": 10,
                "actual_pct": price_jump_pct,
                "mandi": "Hubballi",
            },
            "outbound_call_initiated": True,
            "simulated": True,
        },
    )

    # Trigger actual outbound call
    await trigger_outbound_call(
        farmer_phone=farmer_phone,
        farmer_id=str(farmer.get("id", "")),
        reason=f"price_jump:{commodity}:{price_jump_pct}%",
    )


async def check_and_trigger_alerts(db) -> None:
    """
    Cron job: check all active alerts and trigger outbound calls if conditions met.
    Called by APScheduler every morning.
    """
    settings = get_settings()
    logger.info("Checking alerts for all farmers...")

    # Fetch all alerts
    alerts_resp = await db.table("alerts").select("*, farmers(phone, name, lat, lng)").execute()
    alerts = alerts_resp.data or []

    for alert in alerts:
        farmer = alert.get("farmers") or {}
        farmer_phone = farmer.get("phone", "")
        condition = alert.get("condition_json", {})
        alert_type = alert.get("type", "")

        if not farmer_phone:
            continue

        try:
            if alert_type == "price_jump":
                triggered = await _check_price_jump(db, condition, settings)
            elif alert_type == "rain_risk":
                triggered = await _check_rain_risk(farmer, condition, settings)
            else:
                continue

            if triggered:
                # Update last_triggered
                await db.table("alerts").update(
                    {"last_triggered": datetime.now(timezone.utc).isoformat()}
                ).eq("id", alert["id"]).execute()

                await trigger_outbound_call(
                    farmer_phone=farmer_phone,
                    farmer_id=str(alert.get("farmer_id", "")),
                    reason=f"{alert_type}_alert",
                )
        except Exception as exc:
            logger.error("Alert check failed for farmer %s: %s", farmer_phone, exc)


async def _check_price_jump(db, condition: dict, settings) -> bool:
    """Check if price jumped > threshold since yesterday."""
    commodity = condition.get("commodity", "onion")
    threshold_pct = float(condition.get("threshold_pct", settings.PRICE_JUMP_THRESHOLD_PCT))

    from datetime import date, timedelta
    today = date.today()
    yesterday = today - timedelta(days=1)

    today_resp = (
        await db.table("mandi_prices")
        .select("modal_price")
        .eq("commodity", commodity.lower())
        .eq("price_date", str(today))
        .order("modal_price", desc=True)
        .limit(1)
        .execute()
    )
    yest_resp = (
        await db.table("mandi_prices")
        .select("modal_price")
        .eq("commodity", commodity.lower())
        .eq("price_date", str(yesterday))
        .order("modal_price", desc=True)
        .limit(1)
        .execute()
    )

    today_data = today_resp.data
    yest_data = yest_resp.data
    if not today_data or not yest_data:
        return False

    today_price = float(today_data[0]["modal_price"] or 0)
    yest_price = float(yest_data[0]["modal_price"] or 0)
    if yest_price == 0:
        return False

    jump_pct = ((today_price - yest_price) / yest_price) * 100
    return jump_pct >= threshold_pct


async def _check_rain_risk(farmer: dict, condition: dict, settings) -> bool:
    """Check if heavy rain forecast at farmer's location."""
    lat = farmer.get("lat") or 15.3647
    lng = farmer.get("lng") or 75.1240

    from app.tools.weather import rain_check
    result = await rain_check(lat, lng, hours=48)
    if not result.ok:
        return False
    return result.data.get("probability", 0) >= settings.RAIN_RISK_PROBABILITY
