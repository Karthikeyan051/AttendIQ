"""
Session management router — /api/session/*

Endpoints:
  GET  /api/session/current   → live entity list + stats
  POST /api/session/start     → mark session as started
  POST /api/session/end       → end session, return summary
  GET  /api/session/history   → list past sessions from JSON file
"""

import json
import logging
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Request

logger = logging.getLogger(__name__)
router = APIRouter()

_SESSIONS_PATH = Path(__file__).resolve().parents[2] / "data" / "attendance_sessions.json"


def _get_state(request: Request) -> dict:
    """Helper to retrieve shared_state from app.state."""
    return request.app.state.shared_state


def _get_pipeline(request: Request):
    """Helper to retrieve the PipelineRunner from app.state."""
    return getattr(request.app.state, "pipeline", None)


# ---------------------------------------------------------------------------
# GET /api/session/current
# ---------------------------------------------------------------------------

@router.get("/current")
async def get_current_session(request: Request):
    """
    Returns the live entity snapshot and runtime stats.
    Polled by the frontend attendance table every 2 s.
    """
    state = _get_state(request)
    return {
        "entities": state.get("entities", []),
        "stats": state.get("stats", {}),
        "session_active": state.get("session_active", False),
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }


# ---------------------------------------------------------------------------
# POST /api/session/start
# ---------------------------------------------------------------------------

@router.post("/start")
async def start_session(request: Request):
    """Mark the current attendance session as active."""
    state = _get_state(request)
    state["session_active"] = True
    state["session_started_at"] = datetime.utcnow().isoformat() + "Z"

    pipeline = _get_pipeline(request)
    if pipeline:
        pipeline.start_session()

    logger.info("Session started at %s", state["session_started_at"])
    return {"status": "started", "started_at": state["session_started_at"]}


# ---------------------------------------------------------------------------
# POST /api/session/end
# ---------------------------------------------------------------------------

@router.post("/end")
async def end_session(request: Request):
    """
    End the active session.
    Returns a summary dict and persists the session to disk.
    """
    state = _get_state(request)
    state["session_active"] = False

    ended_at = datetime.utcnow().isoformat() + "Z"
    started_at = state.get("session_started_at", ended_at)

    pipeline = _get_pipeline(request)
    summary = {}
    if pipeline:
        summary = pipeline.end_session()

    summary.setdefault("started_at", started_at)
    summary.setdefault("ended_at", ended_at)
    summary.setdefault("attendees", state.get("entities", []))

    logger.info("Session ended. Attendees: %d", len(summary.get("attendees", [])))
    return summary


# ---------------------------------------------------------------------------
# GET /api/session/history
# ---------------------------------------------------------------------------

@router.get("/history")
async def session_history():
    """
    Returns the list of past sessions from the JSON file on disk.
    Returns an empty list if the file does not exist.
    """
    if not _SESSIONS_PATH.exists():
        return {"sessions": []}

    try:
        with open(_SESSIONS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        sessions = data if isinstance(data, list) else data.get("sessions", [data])
    except Exception as exc:
        logger.warning("Could not load sessions file: %s", exc)
        sessions = []

    return {"sessions": sessions}

