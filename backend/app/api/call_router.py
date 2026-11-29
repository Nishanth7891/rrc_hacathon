"""
Kisan Voice — Browser Call Router for Live Demo.
Enables zero-cost demo over mobile browser (/call) and laptop (/dashboard).
Handles ephemeral fresh sessions, audio/text turns, missed-call callbacks, and alert simulations.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pathlib import Path
from pydantic import BaseModel

from app.config import get_settings
from app.services import session_service
from app.voice import sarvam
from app.voice.pipeline import KisanVoicePipeline
from app.ws.event_bus import event_bus

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/call", tags=["browser-call"])


class JoinSessionRequest(BaseModel):
    session_id: Optional[str] = None
    language: str = "hi"


class TextTurnRequest(BaseModel):
    session_id: str
    text: str
    language: Optional[str] = None


class SimulateAlertRequest(BaseModel):
    alert_type: str = "price_jump"  # "price_jump" or "rain"
    session_id: Optional[str] = None
    crop: Optional[str] = None
    village: Optional[str] = None
    price_jump_pct: Optional[float] = 18.0


@router.post("/session/join")
async def join_session(req: JoinSessionRequest) -> dict[str, Any]:
    """
    Judge joins demo from mobile browser (/call).
    Always creates or resets to a fresh demo session for this judge.
    """
    session = session_service.create_demo_session(req.session_id, req.language)
    session_id = session["session_id"]

    # Notify dashboard of connected judge
    await event_bus.broadcast(
        "judge_connected",
        {
            "session_id": session_id,
            "language": req.language,
            "phone": session["phone"],
            "created_at": session["created_at"],
        },
        call_id=session_id,
    )

    pipeline = KisanVoicePipeline(session_id, req.language)
    greeting = await pipeline.get_initial_greeting()

    return {
        "status": "joined",
        "session_id": session_id,
        "language": req.language,
        "greeting": greeting,
    }


@router.get("/status")
async def get_status(session_id: Optional[str] = None) -> dict[str, Any]:
    """Get active session state or demo status."""
    settings = get_settings()
    session = (
        session_service.get_demo_session(session_id)
        if session_id
        else session_service.get_active_session()
    )
    return {
        "demo_mode": settings.DEMO_MODE,
        "voice_mode": settings.VOICE_MODE,
        "active_session": session,
        "is_connected": session is not None,
    }


@router.post("/turn")
async def process_turn_endpoint(req: TextTurnRequest) -> dict[str, Any]:
    """Process a typed or Web Speech API transcribed turn."""
    session = session_service.get_demo_session(req.session_id)
    lang = req.language or (session.get("language") if session else "hi") or "hi"
    pipeline = KisanVoicePipeline(req.session_id, lang)
    result = await pipeline.process_turn(req.text)
    return result


@router.post("/turn/audio")
async def process_audio_turn_endpoint(
    session_id: str = Form(...),
    language: str = Form("hi"),
    file: UploadFile = File(...),
) -> dict[str, Any]:
    """
    Process browser-recorded audio (webm / mp4 / wav) from mobile browser.
    Transcribes with Sarvam STT, runs dialog pipeline, returns spoken reply.
    """
    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio payload")

    mime_type = file.content_type or "audio/webm"
    logger.info("Received audio turn: %d bytes, mime=%s, lang=%s", len(audio_bytes), mime_type, language)

    # Transcribe via Sarvam AI
    transcript_text = await sarvam.transcribe(audio_bytes, language=language, mime_type=mime_type)
    logger.info("Transcribed audio to text: '%s'", transcript_text)

    pipeline = KisanVoicePipeline(session_id, language)
    if not transcript_text.strip():
        # Fallback if audio was unintelligible
        msg = (
            "माफ़ कीजिए, आवाज़ स्पष्ट नहीं थी। कृपया दोबारा बोलें या नीचे लिखकर बताएं।"
            if language == "hi"
            else "Sorry, could not hear clearly. Please speak again or type below."
        )
        return await pipeline._respond(msg)

    result = await pipeline.process_turn(transcript_text)
    result["transcribed_farmer_text"] = transcript_text
    return result


@router.post("/missed-call")
async def simulate_missed_call(session_id: Optional[str] = None) -> dict[str, Any]:
    """
    Trigger simulated missed-call callback:
    Dashboard tells judge's /call screen an incoming call is ringing.
    """
    session = (
        session_service.get_demo_session(session_id)
        if session_id
        else session_service.get_active_session()
    )
    target_id = session["session_id"] if session else "default"

    # Emit call_ringing event to judge phone and dashboard
    event_payload = {
        "session_id": target_id,
        "caller_name": "Kisan Voice Agent",
        "caller_number": "1800-KISAN-HELP",
        "reason": "missed_call_callback",
        "message": "Missed call received. Calling you back now...",
    }
    await event_bus.broadcast("incoming_call", event_payload, call_id=target_id)
    await event_bus.broadcast("call_initiated", {"direction": "outbound", "type": "callback"}, call_id=target_id)

    return {"status": "ringing", "target_session": target_id}


@router.post("/simulate-alert")
async def simulate_alert_endpoint(req: SimulateAlertRequest) -> dict[str, Any]:
    """
    Simulate proactive price-jump or rain alert for the judge's registered crop/village.
    """
    session = (
        session_service.get_demo_session(req.session_id)
        if req.session_id
        else session_service.get_active_session()
    )

    crop = req.crop or (session["profile"].get("crop") if session else None) or "onion"
    village = req.village or (session["profile"].get("village") if session else None) or "Lasalgaon"
    target_id = session["session_id"] if session else "demo"
    name = (session["profile"].get("name") if session else None) or "Kisan"
    lang = (session.get("language") if session else "hi") or "hi"

    if req.alert_type == "price_jump":
        pct = req.price_jump_pct or 18.0
        new_price = int(1850 * (1 + pct / 100))
        if lang == "hi":
            alert_msg = f"राम राम {name} जी! {village} मंडी में {crop} का भाव {int(pct)}% बढ़कर ₹{new_price} हो गया है। आज बेचने का सही समय है!"
        else:
            alert_msg = f"Greetings {name}! {crop.capitalize()} prices at {village} surged by {int(pct)}% to ₹{new_price}/quintal. Recommended to sell today!"
        reason = "price_jump"
    else:
        # Rain alert
        if lang == "hi":
            alert_msg = f"सावधान {name} जी! {village} क्षेत्र में अगले 36 घंटों में भारी बारिश की चेतावनी है। अपनी कटी हुई फसल सुरक्षित रखें।"
        else:
            alert_msg = f"Alert {name}! Heavy rainfall forecast in {village} area over next 36 hours. Keep harvested crops covered."
        reason = "rain_alert"

    pipeline = KisanVoicePipeline(target_id, lang)
    audio_bytes = await pipeline._synthesize(alert_msg)

    # Broadcast incoming alert call
    await event_bus.broadcast(
        "incoming_call",
        {
            "session_id": target_id,
            "caller_name": "Kisan Agri Alert",
            "caller_number": "1800-AGRI-ALERT",
            "reason": reason,
            "message": alert_msg,
            "audio_base64": sarvam.to_base64(audio_bytes) if audio_bytes else "",
            "is_demo": True,
        },
        call_id=target_id,
    )
    await event_bus.broadcast(
        "alert_triggered",
        {"type": reason, "crop": crop, "village": village, "message": alert_msg, "is_demo": True},
        call_id=target_id,
    )

    return {
        "status": "alert_sent",
        "target_session": target_id,
        "reason": reason,
        "message": alert_msg,
    }


@router.get("/pdf/latest/download")
async def get_latest_pdf() -> FileResponse:
    """Download the most recently generated scheme checklist PDF."""
    settings = get_settings()
    pdf_dir = Path(settings.PDF_OUTPUT_DIR)
    if not pdf_dir.exists():
        raise HTTPException(status_code=404, detail="No PDFs directory found")
    files = list(pdf_dir.glob("*.pdf"))
    if not files:
        raise HTTPException(status_code=404, detail="No PDF generated yet")
    latest_file = max(files, key=lambda f: f.stat().st_mtime)
    return FileResponse(str(latest_file), media_type="application/pdf", filename=latest_file.name)


@router.get("/pdf/{filename}")
async def get_pdf(filename: str) -> FileResponse:
    """Download a specific generated scheme checklist PDF."""
    settings = get_settings()
    pdf_path = Path(settings.PDF_OUTPUT_DIR) / filename
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="PDF file not found")
    return FileResponse(str(pdf_path), media_type="application/pdf", filename=filename)


@router.post("/reset")
async def reset_demo_endpoint() -> dict[str, Any]:
    """Wipes all demo sessions, memory, and dashboard state."""
    res = session_service.reset_all_demo_data()
    await event_bus.broadcast("demo_reset", {"message": "All demo data wiped clean."})
    await event_bus.broadcast("judge_disconnected", {})
    return res
