"""
Seating map router — /api/seats/*

Endpoints:
  GET  /api/seats          → current live seat assignments (from pipeline state)
  GET  /api/seats/layout   → saved room layout JSON (from disk)
  POST /api/seats/layout   → save room layout JSON to disk
"""

import json
import logging
from pathlib import Path

from fastapi import APIRouter, Request
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter()

_LAYOUT_PATH = Path(__file__).resolve().parents[2] / "data" / "seat_layout.json"


class SeatLayout(BaseModel):
    rows: int
    cols: int
    seats: list[dict]  # [{id, row, col, label, x, y}, ...]


# ---------------------------------------------------------------------------
# GET /api/seats
# ---------------------------------------------------------------------------

@router.get("")
async def get_seats(request: Request):
    """
    Returns the current live seat assignments derived from pipeline state.
    Each seat shows the assigned student name and status.
    """
    state = getattr(request.app.state, "shared_state", {})
    entities = state.get("entities", [])

    seats = []
    for e in entities:
        if e.get("seat_id") is not None:
            seats.append({
                "seat_id":    e["seat_id"],
                "person_name": e.get("person_name"),
                "state":      e.get("state", "unknown"),
                "color_hex":  e.get("color_hex", "#374151"),
                "confidence": e.get("recognition_confidence", 0.0),
            })

    return {"seats": seats, "total": len(seats)}


# ---------------------------------------------------------------------------
# GET /api/seats/layout
# ---------------------------------------------------------------------------

@router.get("/layout")
async def get_layout():
    """
    Returns the saved room layout (desk grid positions).
    Returns a default empty layout if none has been saved.
    """
    if not _LAYOUT_PATH.exists():
        return {
            "rows": 4,
            "cols": 6,
            "seats": [],
            "saved": False,
        }
    try:
        with open(_LAYOUT_PATH, "r", encoding="utf-8") as f:
            layout = json.load(f)
        layout["saved"] = True
        return layout
    except Exception as exc:
        logger.warning("Could not load seat layout: %s", exc)
        return {"rows": 4, "cols": 6, "seats": [], "saved": False}


# ---------------------------------------------------------------------------
# POST /api/seats/layout
# ---------------------------------------------------------------------------

@router.post("/layout")
async def save_layout(layout: SeatLayout):
    """
    Persist the room layout (desk grid) to disk.
    Called once by the professor during room setup.
    """
    _LAYOUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    data = layout.model_dump()
    with open(_LAYOUT_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    logger.info("Seat layout saved: %d×%d, %d seats", layout.rows, layout.cols, len(layout.seats))
    return {"status": "saved", "rows": layout.rows, "cols": layout.cols, "seats": len(layout.seats)}

