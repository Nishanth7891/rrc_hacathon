"""
Kisan Voice — Application Configuration
Pydantic BaseSettings; all secrets from environment variables.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App & Demo Mode ──────────────────────────────────────
    APP_ENV: Literal["development", "staging", "production"] = "development"
    APP_PORT: int = 8000
    APP_HOST: str = "0.0.0.0"
    APP_VERSION: str = "1.0.0"
    FRONTEND_URL: AnyHttpUrl = "http://localhost:3000"  # type: ignore[assignment]
    PUBLIC_BASE_URL: str = "http://localhost:8000"

    DEMO_MODE: bool = True
    TELEPHONY_ENABLED: bool = False
    VOICE_MODE: Literal["sarvam", "browser"] = "sarvam"
    WHATSAPP_PROVIDER: Literal["dashboard", "meta", "none"] = "dashboard"
    DEMO_DATA: bool = True

    # ── Supabase ─────────────────────────────────────────────
    SUPABASE_URL: str = ""
    SUPABASE_KEY: str = ""       # service_role key for server-side access

    # ── LLM (Groq) ───────────────────────────────────────────
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"

    # ── Sarvam AI (STT / TTS) ────────────────────────────────
    SARVAM_API_KEY: str = ""
    SARVAM_STT_URL: str = "https://api.sarvam.ai/speech-to-text"
    SARVAM_TTS_URL: str = "https://api.sarvam.ai/text-to-speech"
    SARVAM_TRANSLATE_URL: str = "https://api.sarvam.ai/translate"

    # ── Bhashini (STT fallback) ───────────────────────────────
    BHASHINI_USER_ID: str = ""
    BHASHINI_API_KEY: str = ""
    BHASHINI_PIPELINE_ID: str = ""

    # ── Telephony (Exotel / Plivo — Optional / Disabled in Demo) ──
    EXOTEL_SID: str = ""
    EXOTEL_TOKEN: str = ""
    EXOTEL_CALLER_ID: str = ""
    EXOTEL_API_URL: str = "https://api.exotel.com/v1/Accounts"
    PLIVO_AUTH_ID: str = ""
    PLIVO_AUTH_TOKEN: str = ""
    PLIVO_CALLER_ID: str = "+918041234567"

    # ── WhatsApp Business API ────────────────────────────────
    WHATSAPP_API_URL: str = ""
    WHATSAPP_API_TOKEN: str = ""
    WHATSAPP_FROM_NUMBER: str = ""

    # ── Agmarknet / data.gov.in ──────────────────────────────
    DATA_GOV_API_KEY: str = ""
    DATA_GOV_RESOURCE_ID: str = "9ef84268-d588-465a-a308-a864a43d0070"

    # ── Open-Meteo ───────────────────────────────────────────
    OPEN_METEO_URL: str = "https://api.open-meteo.com/v1/forecast"

    # ── PDF ──────────────────────────────────────────────────
    PDF_OUTPUT_DIR: str = "d:/rrc/backend/pdfs"

    # ── Transport cost assumptions (₹/quintal) ───────────────
    TRANSPORT_COST_NEAR_INR: float = 200.0   # ≤ 50 km
    TRANSPORT_COST_FAR_INR: float = 400.0    # > 50 km
    TRANSPORT_NEAR_KM: float = 50.0

    # ── Alert thresholds ─────────────────────────────────────
    PRICE_JUMP_THRESHOLD_PCT: float = 10.0   # trigger alert if price jumps > 10%
    RAIN_RISK_PROBABILITY: float = 0.60      # trigger if rain probability > 60%
    ALERT_THROTTLE_SECONDS: int = 3600       # don't re-trigger same alert within 1h
    CALL_THROTTLE_SECONDS: int = 60          # ignore missed calls < 60s apart

    # ── Staleness ────────────────────────────────────────────
    MANDI_STALE_HOURS: int = 24

    @property
    def has_sarvam(self) -> bool:
        return bool(self.SARVAM_API_KEY and self.VOICE_MODE == "sarvam")

    @property
    def has_groq(self) -> bool:
        return bool(self.GROQ_API_KEY)

    @property
    def has_supabase(self) -> bool:
        return bool(self.SUPABASE_URL and self.SUPABASE_KEY and not self.SUPABASE_URL.startswith("https://your-project"))

    @property
    def has_plivo(self) -> bool:
        return bool(self.TELEPHONY_ENABLED and self.PLIVO_AUTH_ID and self.PLIVO_AUTH_TOKEN)

    @property
    def has_exotel(self) -> bool:
        return bool(self.TELEPHONY_ENABLED and self.EXOTEL_SID and self.EXOTEL_TOKEN)

    @field_validator("SUPABASE_URL", "SUPABASE_KEY", mode="before")
    @classmethod
    def warn_if_empty(cls, v: str) -> str:
        return v or ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
