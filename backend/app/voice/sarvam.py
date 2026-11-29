"""
Kisan Voice — Sarvam AI STT/TTS client with Bhashini fallback.
"""
from __future__ import annotations

import base64
import logging
from typing import Optional

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

# Sarvam language code map: ISO 639-1 → Sarvam BCP-47
LANG_MAP = {
    "hi": "hi-IN",
    "kn": "kn-IN",
    "mr": "mr-IN",
    "te": "te-IN",
    "ta": "ta-IN",
    "en": "en-IN",
}


def to_base64(data: bytes) -> str:
    """Encode raw bytes to a base64 string."""
    return base64.b64encode(data).decode("utf-8") if data else ""


async def transcribe(audio_bytes: bytes, language: str = "hi", mime_type: str = "audio/wav") -> str:
    """
    Transcribe audio bytes to text using Sarvam AI STT.
    Falls back to Bhashini if Sarvam fails.
    Returns transcribed text string.
    """
    settings = get_settings()
    lang_code = LANG_MAP.get(language, "hi-IN")

    if settings.has_sarvam:
        try:
            return await _sarvam_stt(audio_bytes, lang_code, settings.SARVAM_API_KEY, mime_type)
        except Exception as exc:
            logger.warning("Sarvam STT failed (%s), trying Bhashini", exc)

    if settings.BHASHINI_API_KEY:
        try:
            return await _bhashini_stt(audio_bytes, lang_code, settings)
        except Exception as exc:
            logger.error("Bhashini STT also failed: %s", exc)

    # Last resort: empty string (pipeline will ask farmer to repeat)
    return ""


async def synthesize(text: str, language: str = "hi") -> bytes:
    """
    Convert text to speech using Sarvam AI TTS.
    Returns WAV audio bytes.
    """
    settings = get_settings()
    lang_code = LANG_MAP.get(language, "hi-IN")

    if settings.has_sarvam:
        try:
            return await _sarvam_tts(text, lang_code, settings.SARVAM_API_KEY)
        except Exception as exc:
            logger.warning("Sarvam TTS failed: %s", exc)

    # Return empty bytes — pipeline will play silence/filler
    return b""


async def translate_to_english(text: str, source_language: str = "hi") -> str:
    """Translate vernacular text to English for dashboard subtitles."""
    settings = get_settings()
    if not settings.has_sarvam:
        return text  # Return original if no key
    lang_code = LANG_MAP.get(source_language, "hi-IN")
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                settings.SARVAM_TRANSLATE_URL,
                headers={"api-subscription-key": settings.SARVAM_API_KEY},
                json={
                    "input": text,
                    "source_language_code": lang_code,
                    "target_language_code": "en-IN",
                    "speaker_gender": "Female",
                    "mode": "formal",
                    "model": "mayura:v1",
                },
            )
            resp.raise_for_status()
            return resp.json().get("translated_text", text)
    except Exception as exc:
        logger.warning("Translation failed: %s", exc)
        return text


# ── Private helpers ──────────────────────────────────────────────────────────

async def _sarvam_stt(audio_bytes: bytes, lang_code: str, api_key: str, mime_type: str = "audio/wav") -> str:
    ext = "webm" if "webm" in mime_type else "mp4" if "mp4" in mime_type else "wav"
    filename = f"audio.{ext}"
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            "https://api.sarvam.ai/speech-to-text",
            headers={"api-subscription-key": api_key},
            files={"file": (filename, audio_bytes, mime_type)},
            data={"language_code": lang_code, "model": "saarika:v2"},
        )
        resp.raise_for_status()
        return resp.json().get("transcript", "")


async def _sarvam_tts(text: str, lang_code: str, api_key: str) -> bytes:
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            "https://api.sarvam.ai/text-to-speech",
            headers={"api-subscription-key": api_key},
            json={
                "inputs": [text[:500]],  # Sarvam limit
                "target_language_code": lang_code,
                "speaker": "meera",
                "model": "bulbul:v1",
                "enable_preprocessing": True,
                "speech_sample_rate": 22050,  # 22kHz for better quality
            },
        )
        resp.raise_for_status()
        audio_b64 = resp.json()["audios"][0]
        return base64.b64decode(audio_b64)


async def _bhashini_stt(audio_bytes: bytes, lang_code: str, settings) -> str:
    """Bhashini ULCA pipeline fallback for STT."""
    b64_audio = base64.b64encode(audio_bytes).decode()
    payload = {
        "pipelineTasks": [
            {
                "taskType": "asr",
                "config": {
                    "language": {"sourceLanguage": lang_code[:2]},
                    "serviceId": "",
                    "audioFormat": "wav",
                    "samplingRate": 8000,
                },
            }
        ],
        "inputData": {
            "audio": [{"audioContent": b64_audio}],
        },
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            "https://dhruva-api.bhashini.gov.in/services/inference/pipeline",
            headers={
                "userID": settings.BHASHINI_USER_ID,
                "ulcaApiKey": settings.BHASHINI_API_KEY,
            },
            json=payload,
        )
        resp.raise_for_status()
        output = resp.json()
        source = output["pipelineResponse"][0]["output"][0]["source"]
        return source
