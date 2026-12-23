"""
Qwen AI Chat router — /api/chat/*

Endpoints:
  POST /api/chat         → Q&A with attendance context, SSE streaming response
  POST /api/chat/summary → auto-generate session-end summary (also SSE)

Qwen is served locally by Ollama at http://localhost:11434.
Model: qwen2.5:3b  (falls back to qwen2.5:latest if not found)

Context injection:
  The session's attendance data is formatted as JSON and prepended as a
  system prompt so Qwen can answer natural-language attendance questions.
"""

import json
import logging
import os
from pathlib import Path
from typing import AsyncGenerator, Optional

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter()

_OLLAMA_BASE  = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
_OLLAMA_URL   = f"{_OLLAMA_BASE}/api/chat"
_OLLAMA_TAGS  = f"{_OLLAMA_BASE}/api/tags"
_DETECTED_MODEL: Optional[str] = None
_SESSIONS_PATH = Path(__file__).resolve().parents[2] / "data" / "attendance_sessions.json"
_ENROLLMENTS_PATH = Path(__file__).resolve().parents[2] / "data" / "enrollments" / "enrollments.json"


async def _resolve_ollama_model(client: httpx.AsyncClient) -> str:
    """Detect the best installed Qwen model from Ollama."""
    global _DETECTED_MODEL
    if _DETECTED_MODEL:
        return _DETECTED_MODEL
    try:
        r = await client.get(_OLLAMA_TAGS, timeout=2.0)
        if r.status_code == 200:
            models = [m.get("name", "") for m in r.json().get("models", [])]
            for candidate in ["qwen2.5:3b", "qwen2.5:0.5b", "qwen2.5:latest", "qwen2.5"]:
                for m in models:
                    if candidate in m:
                        _DETECTED_MODEL = m
                        return m
            if models:
                _DETECTED_MODEL = models[0]
                return models[0]
    except Exception:
        pass
    _DETECTED_MODEL = "qwen2.5:0.5b"
    return _DETECTED_MODEL


# ---------------------------------------------------------------------------
# Request model
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    message: str
    include_context: bool = True


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_system_prompt(state: dict) -> str:
    """
    Build a system prompt that injects today's live attendance data into Qwen.
    Keeps the context compact to stay inside the model's context window.
    """
    entities = state.get("entities", [])
    stats    = state.get("stats", {})

    # Summarise entities into a compact list with roles and departments
    present = [
        {
            "name": e.get("person_name"),
            "role": e.get("role", "student"),
            "department": e.get("department", ""),
            "position": e.get("position", ""),
            "confidence": e.get("recognition_confidence"),
            "seat": e.get("seat_id"),
        }
        for e in entities if e.get("is_confirmed")
    ]

    # Load enrolled roster from enrollments.json
    roster_summary: dict = {"students": [], "staff": []}
    if _ENROLLMENTS_PATH.exists():
        try:
            with open(_ENROLLMENTS_PATH, "r", encoding="utf-8") as f:
                raw_enroll = json.load(f)
            for name, val in raw_enroll.items():
                if isinstance(val, dict):
                    role = val.get("role", "student")
                    dept = val.get("department", "")
                    pos = val.get("position", "")
                    roll = val.get("roll_or_id", "")
                    item = {"name": name, "department": dept, "position": pos, "id": roll}
                    if role == "staff":
                        roster_summary["staff"].append(item)
                    else:
                        roster_summary["students"].append(item)
                else:
                    roster_summary["students"].append({"name": name})
        except Exception:
            pass

    # Load latest session from disk for historical context
    session_history: list = []
    if _SESSIONS_PATH.exists():
        try:
            with open(_SESSIONS_PATH, "r", encoding="utf-8") as f:
                raw = json.load(f)
            sessions = raw if isinstance(raw, list) else [raw]
            session_history = sessions[-3:]  # only last 3 sessions
        except Exception:
            pass

    context_data = {
        "live_stats": stats,
        "currently_present": present,
        "enrolled_roster": roster_summary,
        "recent_sessions": session_history,
    }

    return (
        "You are an AI attendance assistant for an academic classroom/department. "
        "You have access to real-time and historical attendance data and the registered roster provided below. "
        "Answer questions about who is present, students vs faculty staff, roles, departments, durations, breaks, and patterns. "
        "Be concise and specific. Use the provided data — do not make anything up.\n\n"
        f"ATTENDANCE & ROSTER DATA:\n{json.dumps(context_data, indent=2)}"
    )


async def _stream_ollama(messages: list[dict]) -> AsyncGenerator[str, None]:
    """
    Stream Ollama API response as Server-Sent Events (SSE).
    Each chunk is yielded as:  data: <token>\n\n
    A final event: data: [DONE]\n\n signals completion.
    """
    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            model = await _resolve_ollama_model(client)
            async with client.stream(
                "POST",
                _OLLAMA_URL,
                json={"model": model, "messages": messages, "stream": True},
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        chunk = json.loads(line)
                        token = chunk.get("message", {}).get("content", "")
                        if token:
                            # Escape newlines for SSE
                            safe_token = token.replace("\n", "\\n")
                            yield f"data: {safe_token}\n\n"
                        if chunk.get("done"):
                            break
                    except json.JSONDecodeError:
                        continue
        except httpx.ConnectError:
            yield "data: ⚠️ Cannot connect to Ollama. Make sure it is running: `ollama serve`\\n\n\n"
        except Exception as exc:
            logger.exception("Ollama streaming error: %s", exc)
            yield f"data: ⚠️ Error: {exc}\\n\n\n"
    yield "data: [DONE]\n\n"


# ---------------------------------------------------------------------------
# POST /api/chat
# ---------------------------------------------------------------------------

@router.post("")
async def chat(body: ChatRequest, request: Request):
    """
    Natural-language Q&A over attendance data.
    Returns an SSE stream — the frontend reads tokens as they arrive.
    """
    state = request.app.state.shared_state if hasattr(request.app.state, "shared_state") else {}

    messages: list[dict] = []
    if body.include_context:
        messages.append({"role": "system", "content": _build_system_prompt(state)})
    messages.append({"role": "user", "content": body.message})

    return StreamingResponse(
        _stream_ollama(messages),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# ---------------------------------------------------------------------------
# POST /api/chat/summary
# ---------------------------------------------------------------------------

@router.post("/summary")
async def session_summary(request: Request):
    """
    Auto-generate a session-end summary using Qwen.
    Called automatically when the user clicks 'End Session'.
    Returns SSE stream of the summary text.
    """
    state = request.app.state.shared_state if hasattr(request.app.state, "shared_state") else {}

    messages = [
        {"role": "system", "content": _build_system_prompt(state)},
        {
            "role": "user",
            "content": (
                "The class session just ended. Please generate a brief attendance summary report. "
                "Include: who was present, total duration, anyone who was away for extended periods, "
                "and any notable observations. Keep it professional and under 150 words."
            ),
        },
    ]

    return StreamingResponse(
        _stream_ollama(messages),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

