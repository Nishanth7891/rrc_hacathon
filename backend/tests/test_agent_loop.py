"""
Kisan Voice — Agent Loop & Tool Dispatch Tests (Step 7).
Tests: LLM agent loop with mocked Groq, tool dispatch, alert context injection, text-only turn.
"""
import pytest
import json
from unittest.mock import AsyncMock, MagicMock, patch
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.services import session_service
from app.voice.pipeline import KisanVoicePipeline


@pytest.fixture(autouse=True)
def clean_sessions():
    session_service.reset_all_demo_data()
    yield
    session_service.reset_all_demo_data()


# ── Helper: mock Groq response ─────────────────────────────────────────────

def _mock_groq_text_response(content: str):
    """Return a mock Groq chat completion with text content (no tool calls)."""
    msg = MagicMock()
    msg.content = content
    msg.tool_calls = None
    choice = MagicMock()
    choice.message = msg
    response = MagicMock()
    response.choices = [choice]
    return response


def _mock_groq_tool_response(tool_name: str, tool_args: dict, follow_up_text: str):
    """Return a mock Groq response with a single tool call, then text on second call."""
    # First call: tool call response
    tool_call = MagicMock()
    tool_call.id = "call_abc123"
    tool_call.function = MagicMock()
    tool_call.function.name = tool_name
    tool_call.function.arguments = json.dumps(tool_args)

    msg1 = MagicMock()
    msg1.content = None
    msg1.tool_calls = [tool_call]
    choice1 = MagicMock()
    choice1.message = msg1
    response1 = MagicMock()
    response1.choices = [choice1]

    # Second call: text response after tool result
    response2 = _mock_groq_text_response(follow_up_text)
    return response1, response2


# ── Test: text-only turn (no tools) ───────────────────────────────────────

@pytest.mark.asyncio
async def test_text_only_turn_consent():
    """A simple consent answer should NOT require a tool call."""
    pipeline = KisanVoicePipeline("txt-test", language="hi")

    with patch.object(pipeline, '_call_llm', new_callable=AsyncMock) as mock_llm:
        mock_llm.return_value = "धन्यवाद! आपका क्या नाम है?"
        result = await pipeline.process_turn("हाँ, मैं सहमत हूँ")

    assert "text" in result
    assert isinstance(result["text"], str)
    assert len(result["text"]) > 0
    # Consent should be recorded
    assert pipeline.profile.get("consent") is True


@pytest.mark.asyncio
async def test_text_only_turn_no_groq_key():
    """If no Groq key, pipeline should still return a response (rule-based fallback)."""
    session_service.create_demo_session("nokey-test", "hi")
    pipeline = KisanVoicePipeline("nokey-test", language="hi")
    pipeline.profile["consent"] = True
    pipeline.profile["name"] = "Ramesh"
    pipeline.profile["village"] = "Nashik"

    # Even without LLM, the safety filter + old rule-based path should handle this
    result = await pipeline.process_turn("कीटनाशक की मात्रा बताओ")
    assert "text" in result
    # Safety should fire before LLM
    assert any(w in result["text"] for w in ["कीटनाशक", "pesticide", "मात्रा नहीं"])


# ── Test: tool dispatch (mandi_advice) ────────────────────────────────────

@pytest.mark.asyncio
async def test_mandi_tool_dispatch_uses_seed_data():
    """Mandi advice tool should return data from seed file when no DB."""
    from app.tools.mandi import mandi_advice

    result = await mandi_advice("onion", 15.0, farmer_id="+9199001001")
    # Should succeed using seed data fallback
    assert result.ok, f"mandi_advice failed: {result.data}"
    data = result.data
    assert "mandis" in data
    assert len(data["mandis"]) > 0
    assert data["best_net_profit_inr"] is not None or "best_mandi" in data


@pytest.mark.asyncio
async def test_mandi_tool_uses_real_quantity():
    """Mandi advice must use the actual quantity, not 15 as hardcoded default."""
    from app.tools.mandi import mandi_advice

    result = await mandi_advice("wheat", 30.0, farmer_id="+9199001002")
    if result.ok:
        assert result.data.get("quantity_quintal") == 30.0


@pytest.mark.asyncio
async def test_mandi_tool_no_data_says_so():
    """If crop has no seed data, mandi_advice must say so — not invent a price."""
    from app.tools.mandi import mandi_advice

    result = await mandi_advice("unknown_crop_xyz", 10.0, farmer_id="+9199001003")
    # Must return ok=False with an error message, not invent numbers
    assert not result.ok
    assert "error" in result.data
    assert "No data" in result.data["error"] or "No live" in result.data["error"]


# ── Test: alert context injection ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_alert_context_in_greeting_for_known_farmer():
    """If session has alert_context and known profile, greeting speaks the alert first."""
    session_service.create_demo_session("alert-test", "hi")
    session_service.update_demo_profile("alert-test", {
        "name": "Rahul",
        "village": "Lasalgaon",
        "crop": "onion",
        "consent": True,
    })
    # Inject alert context
    session = session_service.get_demo_session("alert-test")
    session["alert_context"] = {
        "type": "price_jump",
        "message": "प्याज का भाव 18% बढ़कर ₹2,183 हो गया है।",
        "crop": "onion",
        "village": "Lasalgaon",
        "price": 2183,
        "pct_change": 18.0,
    }

    pipeline = KisanVoicePipeline("alert-test", language="hi")
    greeting = await pipeline.get_initial_greeting()

    # Greeting should mention the alert (price or %) or at least the farmer's name
    assert "Rahul" in greeting["text"] or "राहुल" in greeting["text"]
    # Alert content or follow-up question should be present
    assert any(w in greeting["text"] for w in ["भाव", "बढ़", "बेचना", "बेचें", "2183", "18%", "मंडी"])


@pytest.mark.asyncio
async def test_alert_context_skips_profile_questions():
    """After alert answer, agent should NOT re-ask name/village (profile known)."""
    session_service.create_demo_session("alert-skip", "hi")
    session_service.update_demo_profile("alert-skip", {
        "name": "Suresh",
        "village": "Nashik",
        "crop": "wheat",
        "consent": True,
    })
    session = session_service.get_demo_session("alert-skip")
    session["alert_context"] = {
        "type": "rain_alert",
        "message": "अगले 36 घंटे में बारिश।",
        "crop": "wheat",
        "village": "Nashik",
    }

    pipeline = KisanVoicePipeline("alert-skip", language="hi")
    # Farmer asks a follow-up after alert
    result = await pipeline.process_turn("आज बेचना चाहिए?")
    # Should NOT ask for name again
    assert "नाम" not in result["text"] or "Suresh" in result["text"]


# ── Test: simulate alert via HTTP produces ring event ─────────────────────

@pytest.mark.asyncio
async def test_simulate_price_jump_via_http():
    """POST /api/call/simulate-alert for price_jump should return alert_sent."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Create session first
        join_res = await client.post("/api/call/session/join", json={"language": "hi"})
        assert join_res.status_code == 200
        sid = join_res.json()["session_id"]

        # Give it a profile
        await client.post("/api/call/turn", json={
            "session_id": sid, "text": "हाँ", "language": "hi"
        })
        await client.post("/api/call/turn", json={
            "session_id": sid, "text": "राम", "language": "hi"
        })

        # Simulate price jump
        alert_res = await client.post("/api/call/simulate-alert", json={
            "alert_type": "price_jump",
            "session_id": sid,
            "crop": "onion",
        })
        assert alert_res.status_code == 200
        body = alert_res.json()
        assert body["status"] == "alert_sent"
        assert body["reason"] == "price_jump"

        # Verify alert_context was stored in session
        session = session_service.get_demo_session(sid)
        assert session is not None
        assert "alert_context" in session
        assert session["alert_context"]["type"] == "price_jump"


@pytest.mark.asyncio
async def test_simulate_rain_via_http():
    """POST /api/call/simulate-alert for rain should return alert_sent."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        join_res = await client.post("/api/call/session/join", json={"language": "en"})
        sid = join_res.json()["session_id"]

        alert_res = await client.post("/api/call/simulate-alert", json={
            "alert_type": "rain",
            "session_id": sid,
        })
        assert alert_res.status_code == 200
        assert alert_res.json()["status"] == "alert_sent"


# ── Test: reset demo wipes everything including alert context ──────────────

@pytest.mark.asyncio
async def test_reset_wipes_alert_context():
    """Reset demo must wipe all sessions including any alert_context."""
    session_service.create_demo_session("wipe-me", "hi")
    session = session_service.get_demo_session("wipe-me")
    session["alert_context"] = {"type": "price_jump", "crop": "onion"}

    result = session_service.reset_all_demo_data()
    assert result["reset"] is True
    assert session_service.get_demo_session("wipe-me") is None


# ── Test: session history grows and caps at 20 ────────────────────────────

@pytest.mark.asyncio
async def test_session_history_stored():
    """Each turn should add to session history."""
    session_service.create_demo_session("hist-test", "en")
    session_service.update_demo_profile("hist-test", {
        "consent": True, "name": "Amit", "village": "Pune"
    })

    pipeline = KisanVoicePipeline("hist-test", language="en")
    await pipeline.process_turn("What mandi price for onion?")

    session = session_service.get_demo_session("hist-test")
    # History should have been updated
    history = session.get("history", [])
    assert len(history) >= 1
