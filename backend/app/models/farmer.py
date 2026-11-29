"""
Kisan Voice — Pydantic models for all core entities.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator


# ──────────────────────────────────────────────────────────────
# Shared base
# ──────────────────────────────────────────────────────────────

class ToolResult(BaseModel):
    """Standard return shape for every tool function."""
    ok: bool
    data: Any
    source: str
    as_of: str  # ISO date or datetime string


# ──────────────────────────────────────────────────────────────
# Farmer profile
# ──────────────────────────────────────────────────────────────

SUPPORTED_LANGUAGES: tuple[str, ...] = ("hi", "kn", "mr", "te", "ta")
LAND_UNITS: tuple[str, ...] = ("acre", "bigha", "hectare")


class FarmerCreate(BaseModel):
    phone: str = Field(..., pattern=r"^\+?[0-9]{10,15}$")
    name: Optional[str] = None
    language: str = Field("hi", pattern=r"^(hi|kn|mr|te|ta)$")
    village: Optional[str] = None
    district: Optional[str] = None
    state: Optional[str] = None
    lat: Optional[float] = Field(None, ge=-90, le=90)
    lng: Optional[float] = Field(None, ge=-180, le=180)
    land_size: Optional[float] = Field(None, ge=0)
    land_unit: str = Field("acre", pattern=r"^(acre|bigha|hectare)$")
    bigha_to_ha: float = Field(0.2529, gt=0)
    consent: bool = False


class FarmerUpdate(BaseModel):
    name: Optional[str] = None
    language: Optional[str] = Field(None, pattern=r"^(hi|kn|mr|te|ta)$")
    village: Optional[str] = None
    district: Optional[str] = None
    state: Optional[str] = None
    lat: Optional[float] = Field(None, ge=-90, le=90)
    lng: Optional[float] = Field(None, ge=-180, le=180)
    land_size: Optional[float] = Field(None, ge=0)
    land_unit: Optional[str] = Field(None, pattern=r"^(acre|bigha|hectare)$")
    bigha_to_ha: Optional[float] = Field(None, gt=0)
    consent: Optional[bool] = None


class FarmerOut(BaseModel):
    id: uuid.UUID
    phone: str
    name: Optional[str]
    language: str
    village: Optional[str]
    district: Optional[str]
    state: Optional[str]
    lat: Optional[float]
    lng: Optional[float]
    land_size: Optional[float]
    land_unit: str
    bigha_to_ha: float
    consent: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ──────────────────────────────────────────────────────────────
# Crop
# ──────────────────────────────────────────────────────────────

class CropCreate(BaseModel):
    farmer_id: uuid.UUID
    crop: str
    quantity_quintal: Optional[float] = Field(None, ge=0)
    active: bool = True


class CropOut(CropCreate):
    id: uuid.UUID
    created_at: datetime

    model_config = {"from_attributes": True}


# ──────────────────────────────────────────────────────────────
# Episode
# ──────────────────────────────────────────────────────────────

EpisodeKind = Literal[
    "mandi_query",
    "scheme_check",
    "greeting",
    "alert",
    "data_delete",
    "generic",
]


class EpisodeCreate(BaseModel):
    farmer_id: uuid.UUID
    kind: EpisodeKind
    summary: Optional[str] = None
    payload: Optional[dict[str, Any]] = None


class EpisodeOut(EpisodeCreate):
    id: uuid.UUID
    created_at: datetime

    model_config = {"from_attributes": True}


# ──────────────────────────────────────────────────────────────
# Mandi price
# ──────────────────────────────────────────────────────────────

class MandiPriceOut(BaseModel):
    id: uuid.UUID
    commodity: str
    mandi: Optional[str]
    state: str
    modal_price: float
    min_price: Optional[float]
    max_price: Optional[float]
    price_date: date
    fetched_at: datetime

    model_config = {"from_attributes": True}


class MandiAdviceResult(BaseModel):
    mandis: list[dict[str, Any]]  # [{name, modal_price, net_profit, distance_km, rain_risk}]
    best_mandi: str
    best_net_profit: float
    rain_risk: bool
    rain_probability: float
    price_date: str
    is_stale: bool
    verdict: str  # human-readable one-liner


# ──────────────────────────────────────────────────────────────
# Scheme eligibility
# ──────────────────────────────────────────────────────────────

class EligibilityAnswers(BaseModel):
    land_size: float = Field(..., ge=0)
    land_unit: str = Field("acre", pattern=r"^(acre|bigha|hectare)$")
    crop: str
    state: str
    bank_aadhaar_linked: bool
    is_government_employee: bool = False
    is_income_tax_payer: bool = False
    is_institutional_landholder: bool = False
    # PMFBY specific
    is_loanee_farmer: bool = False
    # KCC specific
    farm_type: str = "owner"   # 'owner' | 'tenant' | 'sharecropper'


class EligibilityResult(BaseModel):
    eligible: bool
    reasons: list[str]
    required_docs: list[str]
    benefit_summary: Optional[str] = None


# ──────────────────────────────────────────────────────────────
# Call
# ──────────────────────────────────────────────────────────────

class CallCreate(BaseModel):
    farmer_id: Optional[uuid.UUID] = None
    mode: Literal["inbound", "outbound", "web_mic"]


class CallOut(CallCreate):
    id: uuid.UUID
    transcript: Optional[list[dict[str, Any]]]
    started_at: datetime
    ended_at: Optional[datetime]

    model_config = {"from_attributes": True}


class TranscriptTurn(BaseModel):
    speaker: Literal["farmer", "agent"]
    text: str
    lang: str              # e.g. 'hi', 'kn'
    english_subtitle: Optional[str] = None
    timestamp: datetime = Field(default_factory=lambda: datetime.utcnow())


# ──────────────────────────────────────────────────────────────
# Alert
# ──────────────────────────────────────────────────────────────

class AlertCreate(BaseModel):
    farmer_id: uuid.UUID
    type: Literal["price_jump", "rain_risk"]
    condition_json: dict[str, Any]


class AlertOut(AlertCreate):
    id: uuid.UUID
    last_triggered: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


# ──────────────────────────────────────────────────────────────
# Impact ledger
# ──────────────────────────────────────────────────────────────

class ImpactCreate(BaseModel):
    farmer_id: Optional[uuid.UUID] = None
    call_id: Optional[uuid.UUID] = None
    kind: Literal["mandi_savings", "scheme_found", "application_prepared"]
    amount_inr: Optional[float] = None
    assumptions: Optional[dict[str, Any]] = None


class ImpactOut(ImpactCreate):
    id: uuid.UUID
    created_at: datetime

    model_config = {"from_attributes": True}


# ──────────────────────────────────────────────────────────────
# WebSocket events
# ──────────────────────────────────────────────────────────────

class WSEvent(BaseModel):
    event: str
    timestamp: datetime
    call_id: Optional[str] = None
    data: dict[str, Any]
