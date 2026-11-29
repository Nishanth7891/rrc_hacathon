"""Webhook handler tests."""
import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient


def test_webhook_accepts_missed_call():
    with patch("app.api.webhook.farmer_service") as ms, \
         patch("app.api.webhook.alert_service") as als, \
         patch("app.api.webhook.event_bus") as eb, \
         patch("app.api.webhook._call_throttle", {}):
        from app.models.farmer import ToolResult
        ms.get_profile = AsyncMock(return_value=ToolResult(ok=True, data=None, source="db", as_of="2026-11-29"))
        als.trigger_outbound_call = AsyncMock()
        eb.broadcast = AsyncMock()

        from app.main import app
        client = TestClient(app)
        response = client.post("/webhook/call", data={
            "From": "+919876543210",
            "To": "+918041234567",
            "Direction": "inbound",
            "Status": "no-answer",
        })
    assert response.status_code == 200


def test_health_endpoint():
    from app.main import app
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "version" in data
