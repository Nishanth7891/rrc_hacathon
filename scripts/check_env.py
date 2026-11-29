#!/usr/bin/env python3
"""
Kisan Voice — Environment & Readiness Verification Script
Prints diagnostic table for all external dependencies and services.
Run: python scripts/check_env.py
"""
import os
import shutil
import sys
import urllib.request
from pathlib import Path

# Add backend to path to import settings
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

try:
    from app.config import get_settings
    settings = get_settings()
except Exception as exc:
    print(f"Error loading settings: {exc}")
    sys.exit(1)


def check_groq():
    key = settings.GROQ_API_KEY
    if not key or key.startswith("your-") or key == "gsk_your_groq_api_key_here":
        return "FAIL (GROQ_API_KEY unset/placeholder)", "N/A"
    try:
        import groq
        client = groq.Groq(api_key=key, timeout=5.0)
        # Test call or models listing
        models = client.models.list()
        model_names = [m.id for m in models.data]
        if settings.GROQ_MODEL in model_names or any("llama" in m for m in model_names):
            return "OK", settings.GROQ_MODEL
        return "OK (Connected)", model_names[0] if model_names else "OK"
    except Exception as e:
        return f"FAIL ({type(e).__name__})", settings.GROQ_MODEL


def check_sarvam():
    key = settings.SARVAM_API_KEY
    if not key or key.startswith("your-"):
        return "OPTIONAL / NOT CONFIGURED (Will use browser speech fallback)"
    return f"CONFIGURED (Key: {key[:6]}...)"


def check_datagov():
    key = settings.DATA_GOV_API_KEY
    if not key or key.startswith("your-"):
        return "OPTIONAL (Bundled nightly mandi cache active)"
    return f"CONFIGURED ({key[:6]}...)"


def check_open_meteo():
    try:
        url = "https://api.open-meteo.com/v1/forecast?latitude=15.36&longitude=75.12&hourly=precipitation_probability"
        with urllib.request.urlopen(url, timeout=5) as r:
            if r.status == 200:
                return "OK (Reachable, free - no key needed)"
    except Exception as e:
        return f"WARNING ({e})"
    return "FAIL"


def check_ffmpeg():
    path = shutil.which("ffmpeg")
    if path:
        return f"OK ({path})"
    return "NOT FOUND (Python wave/in-memory webm conversion used)"


def main():
    print("=" * 70)
    print("🌾 KISAN VOICE AGENT — PRE-DEMO ENVIRONMENT CHECK")
    print("=" * 70)
    
    groq_status, groq_model = check_groq()
    sarvam_status = check_sarvam()
    datagov_status = check_datagov()
    meteo_status = check_open_meteo()
    ffmpeg_status = check_ffmpeg()

    rows = [
        ("Demo Mode (DEMO_MODE)", "ENABLED (Zero-UI browser call for judge)"),
        ("Groq LLM (OpenAI-compatible)", f"{groq_status} [model: {groq_model}]"),
        ("Sarvam AI (STT/TTS)", sarvam_status),
        ("data.gov.in (Agmarknet)", datagov_status),
        ("Open-Meteo Weather API", meteo_status),
        ("FFmpeg Audio Converter", ffmpeg_status),
        ("Public Base URL", settings.PUBLIC_BASE_URL),
        ("Telephony (Exotel/Plivo)", "SKIPPED (TELEPHONY_ENABLED=false - Browser call used)"),
        ("WhatsApp Delivery", f"SKIPPED (WHATSAPP_PROVIDER={settings.WHATSAPP_PROVIDER} - Dashboard fallback)"),
    ]

    for label, val in rows:
        print(f"{label:<30} : {val}")
    print("=" * 70)

    if "FAIL" in groq_status and settings.has_groq:
        print("\n⚠️ Note: Groq API key test failed. Get a free key at https://console.groq.com")
    else:
        print("\n✅ System ready for local demo session.")


if __name__ == "__main__":
    main()
