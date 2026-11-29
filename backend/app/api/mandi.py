"""
Kisan Voice — mandi prices API and alert simulator.
GET  /mandi/prices        → cached mandi prices
POST /alert/simulate      → simulate a price jump (demo)
"""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.database import get_db
from app.services import alert_service
from app.ws.event_bus import event_bus

router = APIRouter(tags=["mandi"])
logger = logging.getLogger(__name__)


@router.get("/mandi/prices")
async def get_mandi_prices(
    commodity: str = Query(..., description="Crop name e.g. 'onion'"),
    state: Optional[str] = Query(None, description="Filter by state"),
    limit: int = Query(20, le=100),
) -> dict:
    """Return cached mandi prices for a commodity."""
    try:
        db = await get_db()
        query = (
            db.table("mandi_prices")
            .select("*")
            .eq("commodity", commodity.lower())
            .order("price_date", desc=True)
            .limit(limit)
        )
        if state:
            query = query.eq("state", state)
        resp = await query.execute()
        prices = resp.data or []

        stale = False
        if prices:
            from datetime import date
            latest = prices[0].get("price_date", "")
            if latest:
                from datetime import datetime
                latest_date = datetime.strptime(latest, "%Y-%m-%d").date()
                stale = (date.today() - latest_date).days >= 1

        return {
            "prices": prices,
            "count": len(prices),
            "as_of": prices[0]["price_date"] if prices else None,
            "stale": stale,
        }
    except Exception as exc:
        logger.exception("Failed to fetch mandi prices")
        raise HTTPException(status_code=500, detail=str(exc))


class SimulateRequest(BaseModel):
    farmer_phone: str
    commodity: str = "onion"
    price_jump_pct: float = 15.0


@router.post("/alert/simulate")
async def simulate_alert(req: SimulateRequest) -> dict:
    """Simulate a price jump event for demo purposes."""
    try:
        await alert_service.simulate_price_jump(
            req.farmer_phone, req.commodity, req.price_jump_pct
        )
        return {"simulated": True, "outbound_call_triggered": True, "event_emitted": True}
    except Exception as exc:
        logger.exception("Alert simulation failed")
        raise HTTPException(status_code=500, detail=str(exc))
