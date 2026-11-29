"""
Kisan Voice — mandi advisor tool.
Fetches cached Agmarknet prices, computes net profit, checks rain risk.
NEVER calls live API during a call — all data from Supabase cache.
"""
from __future__ import annotations

import logging
import math
from datetime import date, datetime, timezone
from typing import Any

from app.config import get_settings
from app.database import get_db
from app.models.farmer import ToolResult
from app.services import farmer_service
from app.tools.weather import rain_check
from app.ws.event_bus import event_bus

logger = logging.getLogger(__name__)


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate distance in km between two lat/lng points."""
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _transport_cost(distance_km: float, quantity_quintal: float, settings) -> float:
    if distance_km <= settings.TRANSPORT_NEAR_KM:
        return settings.TRANSPORT_COST_NEAR_INR * quantity_quintal
    return settings.TRANSPORT_COST_FAR_INR * quantity_quintal


async def mandi_advice(
    commodity: str,
    quantity: float,
    farmer_id: str,
) -> ToolResult:
    """
    Return ranked mandi options with net profit and rain risk.
    Net profit = modal_price × quantity − transport_cost
    """
    settings = get_settings()
    now_str = datetime.now(timezone.utc).isoformat()

    try:
        db = await get_db()

        # 1. Get farmer location
        farmer_resp = await db.table("farmers").select("lat,lng,state").eq("id", str(farmer_id)).maybe_single().execute()
        farmer = farmer_resp.data or {}
        farmer_lat = farmer.get("lat") or 15.3647   # Default: Hubballi
        farmer_lng = farmer.get("lng") or 75.1240
        farmer_state = farmer.get("state", "")

        # 2. Fetch latest cached prices for commodity (prioritise same state, then all states)
        prices_resp = await (
            db.table("mandi_prices")
            .select("*, mandis(lat, lng)")
            .eq("commodity", commodity.lower())
            .order("price_date", desc=True)
            .limit(100)
            .execute()
        )
        all_prices = prices_resp.data or []

        if not all_prices:
            return ToolResult(
                ok=False,
                data={"error": f"No data for {commodity}. Data may not have been fetched yet."},
                source="Agmarknet via data.gov.in",
                as_of=now_str,
            )

        # 3. Determine staleness
        latest_date_str = all_prices[0].get("price_date", "")
        price_date_obj = datetime.strptime(latest_date_str, "%Y-%m-%d").date() if latest_date_str else date.today()
        is_stale = (date.today() - price_date_obj).days >= settings.MANDI_STALE_HOURS // 24

        # 4. Compute net profit for each mandi
        mandi_results: list[dict[str, Any]] = []
        seen_mandis: set[str] = set()

        for price_row in all_prices:
            mandi_name = price_row.get("mandi", "")
            if not mandi_name or mandi_name in seen_mandis:
                continue
            seen_mandis.add(mandi_name)

            # Mandi coordinates from joined mandis table
            mandi_info = price_row.get("mandis") or {}
            mandi_lat = mandi_info.get("lat") or farmer_lat
            mandi_lng = mandi_info.get("lng") or farmer_lng

            distance_km = _haversine_km(farmer_lat, farmer_lng, mandi_lat, mandi_lng)
            transport = _transport_cost(distance_km, quantity, settings)
            modal_price = float(price_row.get("modal_price", 0) or 0)
            gross = modal_price * quantity
            net_profit = gross - transport
            net_per_quintal = modal_price - (transport / quantity if quantity else 0)

            mandi_results.append({
                "name": mandi_name,
                "state": price_row.get("state", ""),
                "modal_price": modal_price,
                "min_price": float(price_row.get("min_price") or 0),
                "max_price": float(price_row.get("max_price") or 0),
                "distance_km": round(distance_km, 1),
                "transport_cost_inr": round(transport, 0),
                "gross_inr": round(gross, 0),
                "net_profit_inr": round(net_profit, 0),
                "net_per_quintal": round(net_per_quintal, 0),
                "price_date": latest_date_str,
                "lat": mandi_lat,
                "lng": mandi_lng,
            })

        if not mandi_results:
            return ToolResult(
                ok=False,
                data={"error": f"No mandi data found for {commodity}"},
                source="Agmarknet via data.gov.in",
                as_of=now_str,
            )

        # 5. Sort by net profit descending
        mandi_results.sort(key=lambda m: m["net_profit_inr"], reverse=True)
        top3 = mandi_results[:3]
        best = top3[0]

        # 6. Rain check for best mandi location
        rain_result = await rain_check(best["lat"], best["lng"])
        rain_expected = rain_result.data.get("rain_expected", False) if rain_result.ok else False
        rain_prob = rain_result.data.get("probability", 0.0) if rain_result.ok else 0.0

        # 7. Build verdict
        verdict = (
            f"Sell at {best['name']} today at ₹{int(best['modal_price'])} per quintal. "
            f"Net profit: ₹{int(best['net_profit_inr'])} for {quantity} quintals."
        )
        if rain_expected:
            verdict += f" ⚠️ Rain expected in 48h ({int(rain_prob*100)}%) — spoilage risk, sell urgently."
        if is_stale:
            verdict += f" Note: Price data is from {latest_date_str} (may be outdated)."

        result_data = {
            "mandis": top3,
            "best_mandi": best["name"],
            "best_net_profit_inr": best["net_profit_inr"],
            "rain_risk": rain_expected,
            "rain_probability": rain_prob,
            "verdict": verdict,
            "price_date": latest_date_str,
            "is_stale": is_stale,
            "quantity_quintal": quantity,
            "commodity": commodity,
        }

        # 8. Emit WS event
        await event_bus.broadcast(
            "tool_called",
            {
                "tool": "mandi_advice",
                "params": {"commodity": commodity, "quantity": quantity, "farmer_id": farmer_id},
                "source": "Agmarknet via data.gov.in",
                "as_of": latest_date_str,
                "result": result_data,
                "ok": True,
            },
        )

        # 9. Record impact
        # Default mandi = lowest price in list (baseline)
        if len(mandi_results) > 1:
            default_price = mandi_results[-1]["modal_price"]
            savings = (best["modal_price"] - default_price) * quantity
            if savings > 0:
                await farmer_service.record_impact(
                    kind="mandi_savings",
                    amount_inr=savings,
                    assumptions={
                        "formula": "savings = (best_price - default_price) * quantity",
                        "default_mandi": mandi_results[-1]["name"],
                        "default_price": default_price,
                        "best_price": best["modal_price"],
                        "quantity_quintal": quantity,
                    },
                    farmer_id=farmer_id,
                )

        return ToolResult(
            ok=True,
            data=result_data,
            source="Agmarknet via data.gov.in",
            as_of=latest_date_str,
        )

    except Exception as exc:
        logger.exception("mandi_advice failed")
        return ToolResult(ok=False, data={"error": str(exc)}, source="Agmarknet via data.gov.in", as_of=now_str)
