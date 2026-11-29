"""Nightly Agmarknet data fetch and cache to Supabase."""
from __future__ import annotations

import asyncio
import logging
import os
import sys
from datetime import date

import httpx

# Allow running from project root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app.config import get_settings
from app.database import get_db

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

# Top commodities and states to cache
COMMODITIES = ["onion", "potato", "tomato", "wheat", "rice", "cotton", "maize", "soyabean"]
STATES = [
    "Karnataka", "Maharashtra", "Gujarat", "Andhra Pradesh",
    "Telangana", "Tamil Nadu", "Uttar Pradesh", "Punjab", "Haryana",
]

RESOURCE_ID = "9ef84268-d588-465a-a308-a864a43d0070"
API_BASE = "https://api.data.gov.in/resource"


async def fetch_commodity_state(
    client: httpx.AsyncClient,
    commodity: str,
    state: str,
    api_key: str,
    limit: int = 500,
) -> list[dict]:
    """Fetch Agmarknet prices for a commodity+state combo."""
    try:
        response = await client.get(
            f"{API_BASE}/{RESOURCE_ID}",
            params={
                "api-key": api_key,
                "format": "json",
                "limit": limit,
                "filters[Commodity]": commodity.title(),
                "filters[State]": state,
            },
            timeout=30.0,
        )
        response.raise_for_status()
        data = response.json()
        return data.get("records", [])
    except Exception as exc:
        logger.warning("Failed to fetch %s / %s: %s", commodity, state, exc)
        return []


def normalise_record(record: dict, commodity: str, state: str) -> dict | None:
    """Normalise an Agmarknet record into our schema."""
    try:
        return {
            "commodity": commodity.lower(),
            "mandi": record.get("Market", "").strip(),
            "state": state,
            "modal_price": float(record.get("Modal_x0020_Price", 0) or 0),
            "min_price": float(record.get("Min_x0020_Price", 0) or 0),
            "max_price": float(record.get("Max_x0020_Price", 0) or 0),
            "price_date": str(date.today()),
        }
    except Exception:
        return None


async def upsert_prices(db, records: list[dict]) -> int:
    """Upsert records into mandi_prices. Returns count inserted."""
    if not records:
        return 0
    try:
        # Delete today's existing records for the same commodity+state to avoid duplicates
        commodities = list({r["commodity"] for r in records})
        states = list({r["state"] for r in records})
        await (
            db.table("mandi_prices")
            .delete()
            .in_("commodity", commodities)
            .in_("state", states)
            .eq("price_date", str(date.today()))
            .execute()
        )
        # Insert fresh batch
        resp = await db.table("mandi_prices").insert(records).execute()
        return len(resp.data or [])
    except Exception as exc:
        logger.error("DB upsert failed: %s", exc)
        return 0


async def run_fetch() -> None:
    settings = get_settings()
    if not settings.DATA_GOV_API_KEY:
        logger.error("DATA_GOV_API_KEY not set — skipping mandi fetch")
        return

    db = await get_db()
    total = 0

    async with httpx.AsyncClient() as client:
        for commodity in COMMODITIES:
            for state in STATES:
                logger.info("Fetching %s / %s ...", commodity, state)
                raw_records = await fetch_commodity_state(
                    client, commodity, state, settings.DATA_GOV_API_KEY
                )
                normalised = [
                    r for r in (normalise_record(rec, commodity, state) for rec in raw_records)
                    if r is not None and r["modal_price"] > 0 and r["mandi"]
                ]
                if normalised:
                    inserted = await upsert_prices(db, normalised)
                    total += inserted
                    logger.info("  → %d records for %s/%s", inserted, commodity, state)
                await asyncio.sleep(0.5)  # Rate limit

    logger.info("Nightly fetch complete: %d total records cached", total)


if __name__ == "__main__":
    asyncio.run(run_fetch())
