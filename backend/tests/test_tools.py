"""Tool unit tests."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.mark.asyncio
async def test_weather_rain_expected():
    from app.tools.weather import rain_check
    with patch("app.tools.weather.httpx.AsyncClient") as mc:
        resp = MagicMock()
        resp.json.return_value = {"hourly": {"precipitation_probability": [80]*48, "precipitation": [5.0]*48}}
        resp.raise_for_status = MagicMock()
        mc.return_value.__aenter__.return_value.get = AsyncMock(return_value=resp)
        result = await rain_check(15.36, 75.12)
    assert result.ok is True
    assert result.data["rain_expected"] is True


@pytest.mark.asyncio
async def test_weather_no_rain():
    from app.tools.weather import rain_check
    with patch("app.tools.weather.httpx.AsyncClient") as mc:
        resp = MagicMock()
        resp.json.return_value = {"hourly": {"precipitation_probability": [10]*48, "precipitation": [0.0]*48}}
        resp.raise_for_status = MagicMock()
        mc.return_value.__aenter__.return_value.get = AsyncMock(return_value=resp)
        result = await rain_check(15.36, 75.12)
    assert result.data["rain_expected"] is False


@pytest.mark.asyncio
async def test_pm_kisan_eligible():
    from app.tools.scheme import check_eligibility
    with patch("app.tools.scheme.event_bus") as mb:
        mb.broadcast = AsyncMock()
        r = await check_eligibility("PM-KISAN", {
            "land_size": 2.0, "land_unit": "acre", "state": "Karnataka",
            "crop": "wheat", "bank_aadhaar_linked": True,
            "is_government_employee": False, "is_income_tax_payer": False,
            "is_institutional_landholder": False
        })
    assert r.ok and r.data["eligible"]


@pytest.mark.asyncio
async def test_kcc_eligible():
    from app.tools.scheme import check_eligibility
    with patch("app.tools.scheme.event_bus") as mb:
        mb.broadcast = AsyncMock()
        r = await check_eligibility("KCC", {
            "land_size": 3.0, "land_unit": "acre", "state": "Punjab",
            "crop": "wheat", "bank_aadhaar_linked": True, "farm_type": "owner"
        })
    assert r.ok


@pytest.mark.asyncio
async def test_memory_get_profile_not_found():
    from app.tools.memory import get_profile
    with patch("app.tools.memory.farmer_service") as ms, \
         patch("app.tools.memory.event_bus") as eb:
        from app.models.farmer import ToolResult
        ms.get_profile = AsyncMock(return_value=ToolResult(ok=True, data=None, source="db", as_of="2026-11-29"))
        eb.broadcast = AsyncMock()
        r = await get_profile("+919999999999")
    assert r.ok is True
    assert r.data is None
