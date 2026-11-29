"""
Kisan Voice — WebSocket broadcast manager.

Maintains a registry of connected dashboard clients and allows any coroutine
in the application to broadcast structured events to all of them.
"""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket
from starlette.websockets import WebSocketState

logger = logging.getLogger(__name__)


class EventBus:
    """Thread-safe (asyncio) registry of active WebSocket connections."""

    def __init__(self) -> None:
        self._connections: dict[str, WebSocket] = {}
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket) -> str:
        """Accept a WebSocket and register it. Returns the connection ID."""
        await ws.accept()
        conn_id = str(uuid.uuid4())
        async with self._lock:
            self._connections[conn_id] = ws
        logger.info("WS connected: %s (total=%d)", conn_id, len(self._connections))
        return conn_id

    async def disconnect(self, conn_id: str) -> None:
        """Remove a connection (safe to call even if already removed)."""
        async with self._lock:
            self._connections.pop(conn_id, None)
        logger.info("WS disconnected: %s (total=%d)", conn_id, len(self._connections))

    async def broadcast(self, event: str, data: Any, call_id: str | None = None) -> None:
        """
        Broadcast a structured event to all connected dashboard clients.

        Shape:
        {
            "event": "<event_type>",
            "timestamp": "<ISO-8601>",
            "call_id": "<uuid or null>",
            "data": {}
        }
        """
        payload = json.dumps(
            {
                "event": event,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "call_id": call_id,
                "data": data,
            },
            default=str,
        )

        dead: list[str] = []
        async with self._lock:
            conns = dict(self._connections)

        for conn_id, ws in conns.items():
            try:
                if ws.client_state == WebSocketState.CONNECTED:
                    await ws.send_text(payload)
            except Exception as exc:  # noqa: BLE001
                logger.warning("WS send failed for %s: %s", conn_id, exc)
                dead.append(conn_id)

        if dead:
            async with self._lock:
                for conn_id in dead:
                    self._connections.pop(conn_id, None)

    async def send_to(self, conn_id: str, event: str, data: Any) -> None:
        """Send an event to a single connection."""
        async with self._lock:
            ws = self._connections.get(conn_id)
        if ws is None:
            return
        payload = json.dumps(
            {
                "event": event,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "call_id": None,
                "data": data,
            },
            default=str,
        )
        try:
            await ws.send_text(payload)
        except Exception as exc:  # noqa: BLE001
            logger.warning("WS send_to failed for %s: %s", conn_id, exc)

    @property
    def connection_count(self) -> int:
        return len(self._connections)


# Singleton — imported by any module that needs to emit events
event_bus = EventBus()
