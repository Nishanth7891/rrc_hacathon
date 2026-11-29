"""
Kisan Voice — health router.
GET /health → {status, version, uptime_seconds, db_connected}
"""
from __future__ import annotations

import time

from fastapi import APIRouter

from app.config import get_settings

router = APIRouter(tags=["health"])

_start = time.time()


@router.get("/health")
async def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "version": settings.APP_VERSION,
        "uptime_seconds": round(time.time() - _start, 1),
        "env": settings.APP_ENV,
    }
