"""
Kisan Voice — weather tool (rain_check via Open-Meteo).
Free API, no key required. Used live during calls (fast enough).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from app.config import get_settings
from app.models.farmer import ToolResult

logger = logging.getLogger(__name__)


async def rain_check(lat: float, lng: float, hours: int = 48) -> ToolResult:
    """
    Check rain forecast via Open-Meteo for a location.
    Returns {rain_expected, probability, max_precipitation_mm, window_hours}.
    """
    settings = get_settings()
    forecast_days = max(1, (hours // 24) + 1)
    now_str = datetime.now(timezone.utc).isoformat()

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                settings.OPEN_METEO_URL,
                params={
                    "latitude": lat,
                    "longitude": lng,
                    "hourly": "precipitation_probability,precipitation",
                    "forecast_days": forecast_days,
                    "timezone": "Asia/Kolkata",
                },
            )
            resp.raise_for_status()
            data = resp.json()

        hourly = data.get("hourly", {})
        probs = hourly.get("precipitation_probability", [])[:hours]
        precip = hourly.get("precipitation", [])[:hours]

        max_prob = max(probs) if probs else 0
        max_mm = max(precip) if precip else 0.0
        rain_expected = max_prob >= int(settings.RAIN_RISK_PROBABILITY * 100)

        return ToolResult(
            ok=True,
            data={
                "rain_expected": rain_expected,
                "probability": max_prob / 100,
                "max_precipitation_mm": max_mm,
                "window_hours": hours,
            },
            source="Open-Meteo (api.open-meteo.com)",
            as_of=now_str,
        )
    except httpx.TimeoutException:
        logger.warning("Open-Meteo timeout for lat=%s lng=%s", lat, lng)
        return ToolResult(
            ok=False,
            data={"rain_expected": False, "probability": 0, "note": "timeout"},
            source="Open-Meteo (api.open-meteo.com)",
            as_of=now_str,
        )
    except Exception as exc:
        logger.exception("rain_check failed: %s", exc)
        return ToolResult(
            ok=False,
            data={"rain_expected": False, "probability": 0, "note": str(exc)},
            source="Open-Meteo (api.open-meteo.com)",
            as_of=now_str,
        )
