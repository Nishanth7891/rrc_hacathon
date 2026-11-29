"""
Kisan Voice — Supabase async database client.
"""
from __future__ import annotations

import logging
from functools import lru_cache

try:
    from supabase._async.client import AsyncClient
except ImportError:
    from supabase import AClient as AsyncClient  # type: ignore[assignment]
from supabase import acreate_client

from app.config import get_settings

logger = logging.getLogger(__name__)

_client: AsyncClient | None = None


async def get_db() -> AsyncClient:
    """Return (and lazily initialise) the shared Supabase async client."""
    global _client
    if _client is None:
        settings = get_settings()
        if not settings.SUPABASE_URL or not settings.SUPABASE_KEY:
            raise RuntimeError(
                "SUPABASE_URL and SUPABASE_KEY must be set in environment / .env"
            )
        _client = await acreate_client(settings.SUPABASE_URL, settings.SUPABASE_KEY)
        logger.info("Supabase client initialised → %s", settings.SUPABASE_URL)
    return _client


async def close_db() -> None:
    """Close the client (called on app shutdown)."""
    global _client
    if _client is not None:
        # supabase-py does not expose an explicit close — nullify reference
        _client = None
        logger.info("Supabase client closed")
