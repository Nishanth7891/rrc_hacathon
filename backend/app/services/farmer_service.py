"""
Kisan Voice — Farmer service (CRUD + episode tracking).
Emits WebSocket events on every state change.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from app.database import get_db
from app.models.farmer import (
    EpisodeCreate,
    EpisodeOut,
    FarmerCreate,
    FarmerOut,
    FarmerUpdate,
    ToolResult,
)
from app.ws.event_bus import event_bus

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────
# Farmer profile
# ──────────────────────────────────────────────────────────────

async def get_profile(phone: str) -> ToolResult:
    """
    Fetch farmer profile by phone number.
    Returns ToolResult with FarmerOut data or None if not found.
    """
    try:
        db = await get_db()
        resp = (
            await db.table("farmers")
            .select("*")
            .eq("phone", _normalise_phone(phone))
            .maybe_single()
            .execute()
        )
        farmer = resp.data
        if farmer is None:
            return ToolResult(
                ok=True,
                data=None,
                source="supabase:farmers",
                as_of=_now_iso(),
            )
        return ToolResult(
            ok=True,
            data=farmer,
            source="supabase:farmers",
            as_of=_now_iso(),
        )
    except Exception as exc:
        logger.exception("get_profile failed for %s", phone)
        return ToolResult(ok=False, data=None, source="supabase:farmers", as_of=_now_iso())


async def save_profile(phone: str, fields: dict[str, Any]) -> ToolResult:
    """
    Upsert farmer profile. Emits 'memory_updated' WS event.
    Never stores Aadhaar numbers — strips them if present.
    """
    # Safety: never store Aadhaar
    fields.pop("aadhaar", None)
    fields.pop("aadhaar_number", None)

    try:
        db = await get_db()
        normalised_phone = _normalise_phone(phone)

        # Check existing
        existing_resp = (
            await db.table("farmers")
            .select("id, name, language, village, state")
            .eq("phone", normalised_phone)
            .maybe_single()
            .execute()
        )
        existing = existing_resp.data

        if existing:
            # Update
            update_data = {k: v for k, v in fields.items() if v is not None}
            resp = (
                await db.table("farmers")
                .update(update_data)
                .eq("phone", normalised_phone)
                .execute()
            )
            updated = resp.data[0] if resp.data else existing

            # Emit WS events for each changed field
            for field, new_val in update_data.items():
                await event_bus.broadcast(
                    "memory_updated",
                    {
                        "farmer_id": existing["id"],
                        "field": field,
                        "old_value": existing.get(field),
                        "new_value": new_val,
                    },
                )
        else:
            # Insert
            insert_data = {"phone": normalised_phone, **fields}
            resp = await db.table("farmers").insert(insert_data).execute()
            updated = resp.data[0] if resp.data else insert_data
            await event_bus.broadcast(
                "memory_updated",
                {
                    "farmer_id": updated.get("id"),
                    "field": "profile_created",
                    "old_value": None,
                    "new_value": updated,
                },
            )

        return ToolResult(
            ok=True,
            data=updated,
            source="supabase:farmers",
            as_of=_now_iso(),
        )
    except Exception as exc:
        logger.exception("save_profile failed for %s", phone)
        return ToolResult(ok=False, data=str(exc), source="supabase:farmers", as_of=_now_iso())


async def delete_profile(phone: str) -> ToolResult:
    """
    Hard-delete all farmer data (GDPR / farmer request).
    Cascades to crops, episodes, alerts, impact_ledger via FK.
    """
    try:
        db = await get_db()
        normalised_phone = _normalise_phone(phone)
        resp = (
            await db.table("farmers")
            .delete()
            .eq("phone", normalised_phone)
            .execute()
        )
        deleted = resp.data
        return ToolResult(
            ok=True,
            data={"deleted": bool(deleted)},
            source="supabase:farmers",
            as_of=_now_iso(),
        )
    except Exception as exc:
        logger.exception("delete_profile failed for %s", phone)
        return ToolResult(ok=False, data=str(exc), source="supabase:farmers", as_of=_now_iso())


# ──────────────────────────────────────────────────────────────
# Episode tracking
# ──────────────────────────────────────────────────────────────

async def update_episode(
    farmer_id: str,
    kind: str,
    summary: Optional[str] = None,
    payload: Optional[dict[str, Any]] = None,
) -> ToolResult:
    """
    Create an episode record for an interaction.
    """
    try:
        db = await get_db()
        insert_data: dict[str, Any] = {
            "farmer_id": str(farmer_id),
            "kind": kind,
        }
        if summary:
            insert_data["summary"] = summary
        if payload:
            insert_data["payload"] = payload

        resp = await db.table("episodes").insert(insert_data).execute()
        episode = resp.data[0] if resp.data else insert_data
        return ToolResult(
            ok=True,
            data=episode,
            source="supabase:episodes",
            as_of=_now_iso(),
        )
    except Exception as exc:
        logger.exception("update_episode failed for farmer %s", farmer_id)
        return ToolResult(ok=False, data=str(exc), source="supabase:episodes", as_of=_now_iso())


async def get_last_episode(farmer_id: str) -> ToolResult:
    """Get the most recent episode for a farmer (for call greeting)."""
    try:
        db = await get_db()
        resp = (
            await db.table("episodes")
            .select("*")
            .eq("farmer_id", str(farmer_id))
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
        episodes = resp.data
        episode = episodes[0] if episodes else None
        return ToolResult(
            ok=True,
            data=episode,
            source="supabase:episodes",
            as_of=_now_iso(),
        )
    except Exception as exc:
        logger.exception("get_last_episode failed for %s", farmer_id)
        return ToolResult(ok=False, data=None, source="supabase:episodes", as_of=_now_iso())


# ──────────────────────────────────────────────────────────────
# Call logging
# ──────────────────────────────────────────────────────────────

async def create_call(
    farmer_id: Optional[str],
    mode: str,
) -> ToolResult:
    """Create a call record and return its ID."""
    try:
        db = await get_db()
        insert_data: dict[str, Any] = {"mode": mode}
        if farmer_id:
            insert_data["farmer_id"] = str(farmer_id)
        resp = await db.table("calls").insert(insert_data).execute()
        call = resp.data[0] if resp.data else {}
        return ToolResult(
            ok=True,
            data=call,
            source="supabase:calls",
            as_of=_now_iso(),
        )
    except Exception as exc:
        logger.exception("create_call failed")
        return ToolResult(ok=False, data=str(exc), source="supabase:calls", as_of=_now_iso())


async def close_call(call_id: str, transcript: list[dict[str, Any]]) -> ToolResult:
    """Mark a call as ended and store transcript."""
    try:
        db = await get_db()
        resp = (
            await db.table("calls")
            .update({"ended_at": _now_iso(), "transcript": transcript})
            .eq("id", str(call_id))
            .execute()
        )
        return ToolResult(
            ok=True,
            data=resp.data[0] if resp.data else {},
            source="supabase:calls",
            as_of=_now_iso(),
        )
    except Exception as exc:
        logger.exception("close_call failed for %s", call_id)
        return ToolResult(ok=False, data=str(exc), source="supabase:calls", as_of=_now_iso())


# ──────────────────────────────────────────────────────────────
# Impact ledger
# ──────────────────────────────────────────────────────────────

async def record_impact(
    kind: str,
    amount_inr: Optional[float],
    assumptions: Optional[dict[str, Any]],
    farmer_id: Optional[str] = None,
    call_id: Optional[str] = None,
) -> ToolResult:
    """Record a ₹ impact entry and broadcast it to the dashboard."""
    try:
        db = await get_db()
        insert_data: dict[str, Any] = {
            "kind": kind,
            "amount_inr": amount_inr,
            "assumptions": assumptions,
        }
        if farmer_id:
            insert_data["farmer_id"] = str(farmer_id)
        if call_id:
            insert_data["call_id"] = str(call_id)

        resp = await db.table("impact_ledger").insert(insert_data).execute()
        record = resp.data[0] if resp.data else insert_data

        await event_bus.broadcast(
            "impact_recorded",
            {
                "kind": kind,
                "amount_inr": amount_inr,
                "assumptions": assumptions,
                "farmer_id": farmer_id,
            },
        )
        return ToolResult(ok=True, data=record, source="supabase:impact_ledger", as_of=_now_iso())
    except Exception as exc:
        logger.exception("record_impact failed")
        return ToolResult(ok=False, data=str(exc), source="supabase:impact_ledger", as_of=_now_iso())


# ──────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalise_phone(phone: str) -> str:
    """Strip spaces/dashes; ensure leading +91 for Indian numbers."""
    phone = phone.strip().replace(" ", "").replace("-", "")
    if phone.startswith("0"):
        phone = "+91" + phone[1:]
    elif len(phone) == 10 and phone.isdigit():
        phone = "+91" + phone
    return phone
