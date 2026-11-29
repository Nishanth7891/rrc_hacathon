"""
Kisan Voice — scheme eligibility checker.
Uses HARDCODED Python rules — never LLM.
Schemes: PM-KISAN, PMFBY, KCC, RythuSiri (Karnataka).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from app.database import get_db
from app.models.farmer import ToolResult
from app.ws.event_bus import event_bus

logger = logging.getLogger(__name__)

ACRE_TO_HA = 0.404686
BIGHA_TO_HA = 0.2529  # North India standard


def _to_hectares(size: float, unit: str) -> float:
    if unit == "hectare":
        return size
    elif unit == "acre":
        return size * ACRE_TO_HA
    elif unit == "bigha":
        return size * BIGHA_TO_HA
    return size * ACRE_TO_HA


def _check_pm_kisan(answers: dict[str, Any]) -> dict[str, Any]:
    """PM-KISAN: ₹6000/year, all farmers except excluded categories."""
    reasons, disqualifiers = [], []
    land_ha = _to_hectares(answers.get("land_size", 0), answers.get("land_unit", "acre"))
    reasons.append(f"Land: {answers['land_size']} {answers.get('land_unit','acre')} = {land_ha:.2f} ha (no maximum limit)")

    if answers.get("is_government_employee"):
        disqualifiers.append("Government employees are excluded from PM-KISAN")
    if answers.get("is_income_tax_payer"):
        disqualifiers.append("Income tax payers are excluded from PM-KISAN")
    if answers.get("is_institutional_landholder"):
        disqualifiers.append("Institutional landholders are excluded from PM-KISAN")
    if not answers.get("bank_aadhaar_linked"):
        disqualifiers.append("Bank-Aadhaar linkage is required for PM-KISAN benefit transfer")
    else:
        reasons.append("Bank-Aadhaar link: confirmed")

    eligible = len(disqualifiers) == 0
    return {
        "eligible": eligible,
        "reasons": reasons,
        "ineligibility_reasons": disqualifiers,
        "required_docs": [
            "Aadhaar card (bank linkage verification)",
            "Land ownership document (Pahani/RTC/Khasra)",
            "Bank passbook (Aadhaar-linked account)",
            "Passport-size photograph",
        ],
        "benefit_summary": "₹6,000 per year in 3 installments of ₹2,000 (Apr, Aug, Dec)",
        "source_url": "https://pmkisan.gov.in",
        "verified_on": "2026-11-01",
    }


def _check_pmfby(answers: dict[str, Any]) -> dict[str, Any]:
    """PMFBY: Pradhan Mantri Fasal Bima Yojana — crop insurance."""
    reasons, disqualifiers = [], []
    land_ha = _to_hectares(answers.get("land_size", 0), answers.get("land_unit", "acre"))
    reasons.append(f"Land: {land_ha:.2f} ha — eligible for crop insurance")

    crop = answers.get("crop", "").lower()
    # Determine season
    kharif_crops = {"onion", "rice", "maize", "cotton", "groundnut", "soyabean", "bajra", "jowar"}
    rabi_crops = {"wheat", "mustard", "gram", "lentil", "potato"}
    if crop in kharif_crops:
        season = "kharif"
        premium_pct = 2.0
    elif crop in rabi_crops:
        season = "rabi"
        premium_pct = 1.5
    else:
        season = "commercial"
        premium_pct = 5.0

    reasons.append(f"Crop '{crop}' classified as {season} — premium: {premium_pct}% of sum insured")

    if not answers.get("bank_aadhaar_linked"):
        disqualifiers.append("Bank-Aadhaar linkage required for PMFBY claim transfer")
    else:
        reasons.append("Bank-Aadhaar link: confirmed")

    eligible = len(disqualifiers) == 0
    return {
        "eligible": eligible,
        "reasons": reasons,
        "ineligibility_reasons": disqualifiers,
        "required_docs": [
            "Aadhaar card",
            "Land records (Pahani/Khasra/RTC)",
            "Sowing certificate (from Patwari/Gram Panchayat)",
            "Bank passbook",
        ],
        "benefit_summary": f"Crop insurance for {season} at {premium_pct}% premium. Claims on crop loss.",
        "source_url": "https://pmfby.gov.in",
        "verified_on": "2026-11-01",
    }


def _check_kcc(answers: dict[str, Any]) -> dict[str, Any]:
    """KCC: Kisan Credit Card — up to ₹3L at 4% interest."""
    reasons, disqualifiers = [], []
    land_ha = _to_hectares(answers.get("land_size", 0), answers.get("land_unit", "acre"))
    farm_type = answers.get("farm_type", "owner")
    reasons.append(f"Farm type: {farm_type} — eligible for KCC")
    reasons.append(f"Land: {land_ha:.2f} ha")

    if not answers.get("bank_aadhaar_linked"):
        disqualifiers.append("Bank-Aadhaar linkage required for KCC")
    else:
        reasons.append("Bank-Aadhaar link: confirmed")

    eligible = len(disqualifiers) == 0
    return {
        "eligible": eligible,
        "reasons": reasons,
        "ineligibility_reasons": disqualifiers,
        "required_docs": [
            "Aadhaar card",
            "Land ownership/tenancy document",
            "Passport-size photograph",
            "KCC application form (from bank)",
        ],
        "benefit_summary": "Revolving credit up to ₹3,00,000 at 4% interest p.a. (3% subvention)",
        "source_url": "https://www.nabard.org/content.aspx?id=591",
        "verified_on": "2026-11-01",
    }


def _check_rythusiri(answers: dict[str, Any]) -> dict[str, Any]:
    """RythuSiri (Karnataka): ₹5,000/year for Karnataka farmers with ≤2 ha land."""
    reasons, disqualifiers = [], []
    state = answers.get("state", "").strip().lower()

    if state not in ("karnataka", "karṇāṭaka"):
        disqualifiers.append("RythuSiri is only for Karnataka farmers")
    else:
        reasons.append("State: Karnataka — eligible for RythuSiri")

    land_ha = _to_hectares(answers.get("land_size", 0), answers.get("land_unit", "acre"))
    if land_ha > 2.0:
        disqualifiers.append(f"Land {land_ha:.2f} ha exceeds 2 ha limit for RythuSiri")
    else:
        reasons.append(f"Land: {land_ha:.2f} ha ≤ 2 ha limit")

    if not answers.get("bank_aadhaar_linked"):
        disqualifiers.append("Bank-Aadhaar linkage required for RythuSiri")
    else:
        reasons.append("Bank-Aadhaar link: confirmed")

    eligible = len(disqualifiers) == 0
    return {
        "eligible": eligible,
        "reasons": reasons,
        "ineligibility_reasons": disqualifiers,
        "required_docs": [
            "Aadhaar card",
            "Land records (RTC — Record of Rights, Tenancy and Crops)",
            "Bank passbook (Aadhaar-linked)",
            "Farmer registration certificate (Raita Samparka Kendra)",
        ],
        "benefit_summary": "₹5,000 per year in 2 installments of ₹2,500",
        "source_url": "https://raitamitra.karnataka.gov.in",
        "verified_on": "2026-11-01",
    }


SCHEME_HANDLERS = {
    "PM-KISAN": _check_pm_kisan,
    "PMFBY": _check_pmfby,
    "KCC": _check_kcc,
    "RythuSiri": _check_rythusiri,
}


async def check_eligibility(scheme: str, answers: dict[str, Any]) -> ToolResult:
    """
    Check farmer eligibility for a scheme using hardcoded Python rules.
    Never uses LLM for eligibility decisions.
    """
    now_str = datetime.now(timezone.utc).isoformat()

    handler = SCHEME_HANDLERS.get(scheme)
    if not handler:
        return ToolResult(
            ok=False,
            data={"error": f"Unknown scheme: {scheme}. Supported: {list(SCHEME_HANDLERS.keys())}"},
            source="scheme_rules (hardcoded)",
            as_of=now_str,
        )

    result_data = handler(answers)

    # Emit WS event
    await event_bus.broadcast(
        "tool_called",
        {
            "tool": "check_eligibility",
            "params": {"scheme": scheme, "answers": answers},
            "source": f"scheme_rules (hardcoded, verified {result_data.get('verified_on','')})",
            "as_of": result_data.get("verified_on", now_str),
            "result": {
                "eligible": result_data["eligible"],
                "scheme": scheme,
                "reasons_count": len(result_data["reasons"]),
                "disqualifiers": result_data.get("ineligibility_reasons", []),
            },
            "ok": True,
        },
    )

    return ToolResult(
        ok=True,
        data=result_data,
        source=f"scheme_rules:{scheme} (source: {result_data.get('source_url','')})",
        as_of=result_data.get("verified_on", now_str),
    )
