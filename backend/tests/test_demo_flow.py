"""
Kisan Voice — Live Hackathon Demo Flow Tests.
Verifies the zero-barrier demo requirements:
1. Every judge starts from zero (no preloaded data).
2. Session isolation between judges.
3. Deterministic onboarding (Consent -> Name -> Village -> Crop/Scheme).
4. Memory across calls (second call remembers previous interaction).
5. Safety refusal for out-of-scope (pesticides, disease).
6. Demo reset wipes all state.
"""
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.services import session_service
from app.voice.pipeline import KisanVoicePipeline


@pytest.fixture(autouse=True)
def clean_sessions():
    """Wipe demo sessions before and after every test."""
    session_service.reset_all_demo_data()
    yield
    session_service.reset_all_demo_data()


@pytest.mark.asyncio
async def test_fresh_judge_session_starts_from_zero():
    """Judge starts completely fresh: no name, village, crop, or consent."""
    session = session_service.create_demo_session("judge-01", language="hi")
    assert session["session_id"] == "judge-01"
    assert session["profile"]["name"] is None
    assert session["profile"]["village"] is None
    assert session["profile"]["crop"] is None
    assert session["profile"]["consent"] is False

    # Pipeline initial greeting must ask for consent
    pipeline = KisanVoicePipeline("judge-01", language="hi")
    greeting = await pipeline.get_initial_greeting()
    assert "सहमत" in greeting["text"] or "सहमति" in greeting["text"]


@pytest.mark.asyncio
async def test_session_isolation_between_judges():
    """Two different judges have completely independent ephemeral data."""
    s1 = session_service.create_demo_session("judge-A", language="hi")
    s2 = session_service.create_demo_session("judge-B", language="en")

    session_service.update_demo_profile("judge-A", {"name": "Ramesh", "crop": "onion"})
    session_service.update_demo_profile("judge-B", {"name": "Sunil", "crop": "wheat"})

    assert session_service.get_demo_session("judge-A")["profile"]["name"] == "Ramesh"
    assert session_service.get_demo_session("judge-B")["profile"]["name"] == "Sunil"
    assert session_service.get_demo_session("judge-A")["profile"]["crop"] == "onion"
    assert session_service.get_demo_session("judge-B")["profile"]["crop"] == "wheat"


@pytest.mark.asyncio
async def test_full_onboarding_conversation_flow():
    """Tests Consent -> Name -> Village -> Mandi Advice in sequence."""
    pipeline = KisanVoicePipeline("flow-test", language="hi")

    # Step 1: Farmer gives consent
    turn1 = await pipeline.process_turn("हाँ, मैं सहमत हूँ")
    assert "नाम" in turn1["text"]
    assert pipeline.profile["consent"] is True

    # Step 2: Farmer states Name
    turn2 = await pipeline.process_turn("मेरा नाम राहुल है")
    assert "राहुल" in turn2["text"]
    assert "गांव" in turn2["text"] or "गाँव" in turn2["text"] or "जिला" in turn2["text"]
    assert pipeline.profile["name"] in ["Rahul", "राहुल"]

    # Step 3: Farmer states Village
    turn3 = await pipeline.process_turn("मैं लासलगांव से हूँ")
    assert pipeline.profile["village"] in ["Lasalgaon", "लासलगांव"]
    assert "भाव" in turn3["text"] or "फसल" in turn3["text"]

    # Step 4: Mandi Advice query
    turn4 = await pipeline.process_turn("15 क्विंटल प्याज बेचना है")
    assert "लासलगांव" in turn4["text"] or "मंडी" in turn4["text"]
    assert pipeline.profile["crop"] == "onion"
    assert pipeline.profile["quantity_quintal"] == 15.0


@pytest.mark.asyncio
async def test_second_call_memory_remembers_farmer():
    """Second call genuinely greets by name and remembers the prior crop."""
    # Preload session profile simulating first call completion
    session_service.create_demo_session("mem-judge", language="hi")
    session_service.update_demo_profile("mem-judge", {
        "name": "Rahul",
        "village": "Lasalgaon",
        "crop": "onion",
        "consent": True,
    })

    pipeline = KisanVoicePipeline("mem-judge", language="hi")
    greeting = await pipeline.get_initial_greeting()

    # Must greet with Rahul and remember onion
    assert "Rahul" in greeting["text"]
    assert "onion" in greeting["text"] or "प्याज़" in greeting["text"] or "Lasalgaon" in greeting["text"]


@pytest.mark.asyncio
async def test_out_of_scope_guardrail():
    """Agent strictly refuses pesticide dosage or medical advice."""
    pipeline = KisanVoicePipeline("safety-test", language="hi")
    pipeline.profile["consent"] = True
    pipeline.profile["name"] = "Amit"
    pipeline.profile["village"] = "Pune"

    reply = await pipeline.process_turn("मुझे कीटनाशक की सही मात्रा बताओ")
    assert "कीटनाशक की मात्रा नहीं बताता" in reply["text"]


@pytest.mark.asyncio
async def test_farmer_delete_data_request():
    """Farmer says 'delete my data' -> system wipes memory."""
    pipeline = KisanVoicePipeline("delete-test", language="en")
    pipeline.profile["consent"] = True
    pipeline.profile["name"] = "Vikas"

    res = await pipeline.process_turn("Please delete my data")
    assert "deleted" in res["text"].lower()
    # Session data wiped
    assert session_service.get_demo_session("delete-test") is None


@pytest.mark.asyncio
async def test_api_endpoints_via_http():
    """Test FastAPI call router endpoints over HTTP."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Join session
        join_res = await client.post("/api/call/session/join", json={"language": "hi"})
        assert join_res.status_code == 200
        data = join_res.json()
        assert data["status"] == "joined"
        session_id = data["session_id"]

        # Text turn
        turn_res = await client.post("/api/call/turn", json={
            "session_id": session_id,
            "text": "हाँ, मैं सहमत हूँ",
            "language": "hi",
        })
        assert turn_res.status_code == 200
        assert "नाम" in turn_res.json()["text"]

        # Simulate missed call
        missed_res = await client.post("/api/call/missed-call", params={"session_id": session_id})
        assert missed_res.status_code == 200
        assert missed_res.json()["status"] == "ringing"

        # Simulate alert
        alert_res = await client.post("/api/call/simulate-alert", json={
            "alert_type": "price_jump",
            "session_id": session_id,
        })
        assert alert_res.status_code == 200
        assert alert_res.json()["status"] == "alert_sent"

        # Reset demo
        reset_res = await client.post("/api/call/reset")
        assert reset_res.status_code == 200
        assert reset_res.json()["reset"] is True
