"""
Kisan Voice — FastAPI application entry point.
Mounts all routers, sets up WebSocket, manages lifespan.
"""
from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.ws.event_bus import event_bus

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

START_TIME = time.time()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Startup / shutdown lifecycle."""
    settings = get_settings()

    # Ensure PDF output directory exists
    os.makedirs(settings.PDF_OUTPUT_DIR, exist_ok=True)
    logger.info("PDF output dir: %s", settings.PDF_OUTPUT_DIR)

    logger.info("Kisan Voice backend starting — env=%s", settings.APP_ENV)
    yield
    logger.info("Kisan Voice backend shutting down")


settings = get_settings()

app = FastAPI(
    title="Kisan Voice Agent",
    version=settings.APP_VERSION,
    description="Voice-first agri agent for Indian farmers",
    lifespan=lifespan,
)

# CORS — allow dashboard origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        str(settings.FRONTEND_URL),
        "http://localhost:3000",
        "https://antique-occurring-started-distribution.trycloudflare.com",
        # Allow any trycloudflare.com origin for demo tunnels
    ],
    allow_origin_regex=r"https://.*\.trycloudflare\.com",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ──────────────────────────────────────────────────────────────────
from app.api.health import router as health_router       # noqa: E402
from app.api.farmer import router as farmer_router       # noqa: E402
from app.api.webhook import router as webhook_router     # noqa: E402
from app.api.mandi import router as mandi_router         # noqa: E402
from app.api.call_router import router as call_router     # noqa: E402

app.include_router(health_router)
app.include_router(farmer_router, prefix="/farmer", tags=["farmer"])
app.include_router(webhook_router, prefix="/webhook", tags=["telephony"])
app.include_router(mandi_router, tags=["mandi"])
app.include_router(call_router, prefix="/api")
app.include_router(call_router)


# ── WebSocket endpoint ───────────────────────────────────────────────────────
@app.websocket("/ws/dashboard")
async def websocket_dashboard(ws: WebSocket) -> None:
    """Real-time event stream for the glass-box dashboard."""
    conn_id = await event_bus.connect(ws)
    try:
        # Send welcome event
        await event_bus.send_to(
            conn_id,
            "connected",
            {"client_count": event_bus.connection_count, "version": settings.APP_VERSION},
        )
        # Keep connection alive; broadcast happens from tool/service layer
        while True:
            # Echo any incoming text (ping/pong or simulate commands)
            try:
                msg = await ws.receive_text()
                # Handle simulate_price_jump from dashboard
                import json as _json
                try:
                    cmd = _json.loads(msg)
                    if cmd.get("action") == "simulate_price_jump":
                        from app.services.alert_service import simulate_price_jump
                        await simulate_price_jump(
                            cmd.get("farmer_phone", ""),
                            cmd.get("commodity", "onion"),
                            float(cmd.get("price_jump_pct", 15)),
                        )
                except Exception:
                    pass
            except WebSocketDisconnect:
                break
    finally:
        await event_bus.disconnect(conn_id)
