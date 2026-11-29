"""
Kisan Voice — Session & Demo State Manager
Manages ephemeral demo farmer sessions for judges.
Every judge starts from zero (fresh profile, no shared state).
Allows complete reset from dashboard or when a new judge taps Join.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

logger = logging.getLogger(__name__)

# In-memory storage for active demo sessions (keyed by session_id)
# session_id -> {
#    "session_id": str,
#    "phone": str, (placeholder e.g. +919900000001)
#    "language": str, (hi/en/mr)
#    "joined_at": str,
#    "state": str, ('joined' | 'calling' | 'active' | 'ended')
#    "profile": dict, (name, village, crop, quantity, consent)
#    "history": list[dict],
# }
_DEMO_SESSIONS: dict[str, dict[str, Any]] = {}

# Counter for unique placeholder phone numbers
_PHONE_COUNTER = 1000

# Active session ID for single-judge live phone connection
_ACTIVE_JUDGE_SESSION_ID: Optional[str] = None


def create_demo_session(session_id: Optional[str] = None, language: str = "hi") -> dict[str, Any]:
    """Create a completely fresh session for a new judge."""
    global _PHONE_COUNTER, _ACTIVE_JUDGE_SESSION_ID
    if not session_id:
        session_id = str(uuid.uuid4())[:8]

    _PHONE_COUNTER += 1
    fake_phone = f"+9199{_PHONE_COUNTER:08d}"

    session = {
        "session_id": session_id,
        "phone": fake_phone,
        "language": language,
        "state": "joined",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "profile": {
            "phone": fake_phone,
            "language": language,
            "consent": False,
            "name": None,
            "village": None,
            "crop": None,
            "quantity_quintal": None,
            "state": "Maharashtra", # default state for Lasalgaon/Hubballi
            "lat": 20.14,
            "lng": 74.22,
        },
        "episodes": [],
        "transcripts": [],
        "alerts": [],
        "history": [],        # last N conversation turns for LLM context
        "alert_context": None, # proactive alert payload if incoming call was an alert
        "phase": "discover",  # discover | analyze | qa
    }
    _DEMO_SESSIONS[session_id] = session
    _ACTIVE_JUDGE_SESSION_ID = session_id
    logger.info("Created new fresh demo session: %s (phone=%s, lang=%s)", session_id, fake_phone, language)
    return session


def get_demo_session(session_id: str) -> Optional[dict[str, Any]]:
    return _DEMO_SESSIONS.get(session_id)


def get_active_session() -> Optional[dict[str, Any]]:
    global _ACTIVE_JUDGE_SESSION_ID
    if _ACTIVE_JUDGE_SESSION_ID and _ACTIVE_JUDGE_SESSION_ID in _DEMO_SESSIONS:
        return _DEMO_SESSIONS[_ACTIVE_JUDGE_SESSION_ID]
    if _DEMO_SESSIONS:
        # Return most recently created
        return list(_DEMO_SESSIONS.values())[-1]
    return None


def update_demo_profile(session_id: str, fields: dict[str, Any]) -> dict[str, Any]:
    session = _DEMO_SESSIONS.get(session_id)
    if not session:
        session = create_demo_session(session_id)
    session["profile"].update(fields)
    return session["profile"]


def add_demo_episode(session_id: str, summary: str, payload: Optional[dict] = None) -> None:
    session = _DEMO_SESSIONS.get(session_id)
    if session:
        session["episodes"].append({
            "summary": summary,
            "payload": payload or {},
            "created_at": datetime.now(timezone.utc).isoformat(),
        })


def reset_all_demo_data() -> dict[str, Any]:
    """Wipes all demo farmers, calls, alerts, and sessions."""
    global _DEMO_SESSIONS, _ACTIVE_JUDGE_SESSION_ID
    count = len(_DEMO_SESSIONS)
    _DEMO_SESSIONS.clear()
    _ACTIVE_JUDGE_SESSION_ID = None
    logger.info("Demo data reset: cleared %d sessions", count)
    return {"reset": True, "cleared_sessions": count}
