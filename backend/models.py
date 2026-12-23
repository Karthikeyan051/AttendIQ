"""
Pydantic request / response models for the AI Attendance FastAPI backend.
All API schemas are defined here to keep routers thin and testable.
"""

from typing import Optional
from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Entity & stream models
# ---------------------------------------------------------------------------

class EntityModel(BaseModel):
    """Serialisable snapshot of a single tracked person in one frame."""
    track_id: int
    person_name: Optional[str] = None
    role: str = "student"       # "student" | "staff"
    department: str = ""        # e.g. "Computer Science"
    position: str = ""          # e.g. "Professor", "HOD", "Student"
    is_confirmed: bool
    recognition_confidence: float
    bbox: list[float]           # [x1, y1, x2, y2]
    seat_id: Optional[int] = None
    state: str                  # "confirmed", "uncertain", "unknown", "grace"
    color_hex: str              # CSS hex colour, e.g. "#22c55e"


class StatsModel(BaseModel):
    """Per-frame runtime statistics broadcast alongside entity data."""
    fps: float
    present_count: int
    total_in_room: int
    active_desks: int
    session_active: bool
    app_mode: str               # "college" | "office"
    overlay_mode: str           # "brackets" | "box" | "silhouette"
    debug_mode: bool


class StreamPayload(BaseModel):
    """Full JSON payload sent over WebSocket before each JPEG frame."""
    entities: list[EntityModel]
    stats: StatsModel
    timestamp: str


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    """Body for POST /api/chat."""
    message: str
    include_context: bool = True


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

class SettingsUpdate(BaseModel):
    """Partial update model for POST /api/settings."""
    overlay_mode: Optional[str] = None      # "box" | "brackets" | "silhouette"
    app_mode: Optional[str] = None          # "college" | "office"
    debug_mode: Optional[bool] = None
    similarity_threshold: Optional[float] = None
    grace_period_seconds: Optional[float] = None


# ---------------------------------------------------------------------------
# Session
# ---------------------------------------------------------------------------

class SessionSummary(BaseModel):
    """Returned when a session is ended."""
    session_id: str
    started_at: str
    ended_at: str
    duration_minutes: float
    attendees: list[dict]


# ---------------------------------------------------------------------------
# Seats
# ---------------------------------------------------------------------------

class SeatLayout(BaseModel):
    """Grid layout saved / retrieved from disk."""
    rows: int
    cols: int
    seats: list[dict]           # arbitrary per-seat metadata


# ---------------------------------------------------------------------------
# Enrollment (Student & Staff)
# ---------------------------------------------------------------------------

class PersonEnrollRequest(BaseModel):
    """Body for POST /api/students/enroll."""
    name: str
    role: str = "student"       # "student" | "staff"
    department: str = "General"
    position: str = "Student"   # e.g. "Professor", "HOD", "Assistant Professor", "Student"
    roll_or_id: str = ""        # Student Roll No or Staff Employee ID
    snapshots: list[str] = []   # Base64 encoded JPEG face snapshots captured in browser
