"""
Kisan Voice — Pydantic models for mandi data.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class MandiPrice(BaseModel):
    """A single mandi price record from Agmarknet/Supabase."""

    id: Optional[uuid.UUID] = None
    mandi_name: str
    district: str
    state: str
    commodity: str
    variety: Optional[str] = None
    modal_price: float = Field(..., description="Price in ₹/quintal")
    min_price: Optional[float] = None
    max_price: Optional[float] = None
    lat: Optional[float] = Field(None, ge=-90, le=90)
    lng: Optional[float] = Field(None, ge=-180, le=180)
    price_date: date
    fetched_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class MandiRanked(BaseModel):
    """A mandi ranked by net profit for a farmer."""

    mandi_name: str
    district: str
    state: str
    commodity: str
    modal_price: float
    distance_km: float
    transport_cost_per_quintal: float
    net_price_per_quintal: float
    net_profit: float
    rain_risk: bool
    rain_probability: Optional[float] = None
    verdict: str  # "GO" | "WAIT" | "SKIP"
    price_date: str


class MandiAdviceResult(BaseModel):
    """Full result of a mandi_advice call."""

    ok: bool
    farmer_phone: Optional[str] = None
    commodity: str
    quantity_quintals: float
    ranked_mandis: list[MandiRanked]
    recommendation: str
    source: str
    as_of: str


class MandiPriceFilter(BaseModel):
    """Query parameters for GET /mandi/prices."""

    commodity: Optional[str] = None
    state: Optional[str] = None
    district: Optional[str] = None
    limit: int = Field(50, ge=1, le=200)


class AlertSimulateRequest(BaseModel):
    """Body for POST /alert/simulate."""

    farmer_phone: str
    commodity: str
    price_jump_pct: float = Field(10.0, ge=0, le=200)
