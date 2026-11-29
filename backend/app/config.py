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

    # ── App ──────────────────────────────────────────────────
    APP_ENV: Literal["development", "staging", "production"] = "development"
    APP_PORT: int = 8000
    APP_VERSION: str = "0.1.0"
    FRONTEND_URL: AnyHttpUrl = "http://localhost:3000"  # type: ignore[assignment]

    # ── Supabase ─────────────────────────────────────────────
    SUPABASE_URL: str = ""
    SUPABASE_KEY: str = ""       # service_role key for server-side access

    # ── Sarvam AI (STT / TTS) ────────────────────────────────
    SARVAM_API_KEY: str = ""
    SARVAM_STT_URL: str = "https://api.sarvam.ai/speech-to-text"
    SARVAM_TTS_URL: str = "https://api.sarvam.ai/text-to-speech"
    SARVAM_TRANSLATE_URL: str = "https://api.sarvam.ai/translate"

    # ── Bhashini (STT fallback) ───────────────────────────────
    BHASHINI_USER_ID: str = ""
    BHASHINI_API_KEY: str = ""
    BHASHINI_PIPELINE_ID: str = ""

    # ── Anthropic (LLM — extraction + phrasing only) ─────────
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-3-5-haiku-20241022"

    # ── Telephony (Exotel) ───────────────────────────────────
    EXOTEL_SID: str = ""
    EXOTEL_TOKEN: str = ""
    EXOTEL_CALLER_ID: str = ""
    EXOTEL_API_URL: str = "https://api.exotel.com/v1/Accounts"
    PLIVO_AUTH_ID: str = ""
    PLIVO_AUTH_TOKEN: str = ""

    # ── WhatsApp Business API ────────────────────────────────
    WHATSAPP_API_URL: str = ""
    WHATSAPP_API_TOKEN: str = ""
    WHATSAPP_FROM_NUMBER: str = ""

    # ── Agmarknet / data.gov.in ──────────────────────────────
    DATA_GOV_API_KEY: str = ""
    DATA_GOV_RESOURCE_ID: str = "9ef84268-d588-465a-a308-a864a43d0070"  # Agmarknet resource

    # ── Open-Meteo ───────────────────────────────────────────
    OPEN_METEO_URL: str = "https://api.open-meteo.com/v1/forecast"

    # ── PDF ──────────────────────────────────────────────────
    PDF_OUTPUT_DIR: str = "/tmp/kisan_pdfs"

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
        return bool(self.SARVAM_API_KEY)

    @property
    def has_supabase(self) -> bool:
        return bool(self.SUPABASE_URL and self.SUPABASE_KEY)

    @property
    def has_anthropic(self) -> bool:
        return bool(self.ANTHROPIC_API_KEY)

    @field_validator("SUPABASE_URL", "SUPABASE_KEY", mode="before")
    @classmethod
    def warn_if_empty(cls, v: str) -> str:
        # Allow empty during local dev; will fail at runtime when used
        return v


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
