"""
Kisan Voice — Pydantic models for scheme eligibility rules and answers.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class SchemeName(str, Enum):
    PM_KISAN = "PM-KISAN"
    PMFBY = "PMFBY"
    KCC = "KCC"
    RYTHY_SIRI = "RythuSiri"


class SchemeAnswers(BaseModel):
    """
    Answers collected from the farmer during the scheme navigation flow.
    All fields are optional; the eligibility checker handles missing data gracefully.
    """

    # Common
    is_farmer: Optional[bool] = None
    has_land: Optional[bool] = None
    land_size_acres: Optional[float] = Field(None, ge=0)
    state: Optional[str] = None

    # PM-KISAN specific
    is_institutional_farmer: Optional[bool] = None  # trusts, companies, etc.
    is_govt_employee: Optional[bool] = None
    pays_income_tax: Optional[bool] = None
    has_bank_account: Optional[bool] = None
    aadhaar_bank_linked: Optional[bool] = None  # yes/no only, never the number

    # PMFBY specific
    has_crop_loan: Optional[bool] = None
    crop_name: Optional[str] = None
    is_notified_crop: Optional[bool] = None

    # KCC specific
    has_kcc: Optional[bool] = None
    has_good_credit_history: Optional[bool] = None
    is_tenant_farmer: Optional[bool] = None

    # RythuSiri specific (Telangana)
    is_telangana_resident: Optional[bool] = None
    has_pattadar_passbook: Optional[bool] = None


class EligibilityResult(BaseModel):
    """Result of scheme eligibility check."""

    scheme: str
    eligible: bool
    reasons: list[str]
    required_docs: list[str]
    benefit_summary: str
    source: str = "hardcoded_rules_v1"
    as_of: str


class SchemeInfo(BaseModel):
    """Static info about a scheme."""

    name: str
    full_name: str
    authority: str
    benefit_summary: str
    required_docs: list[str]
    eligibility_criteria: list[str]
