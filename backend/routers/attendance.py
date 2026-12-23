"""
Attendance records router — /api/attendance/* and /api/export/*

Endpoints:
  GET /api/attendance           → attendance records (optional ?date=YYYY-MM-DD)
  GET /api/attendance/export/csv  → download CSV export
  GET /api/attendance/export/json → download JSON export
"""

import csv
import io
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

logger = logging.getLogger(__name__)
router = APIRouter()

_SESSIONS_PATH = Path(__file__).resolve().parents[2] / "data" / "attendance_sessions.json"
_CSV_LOG_PATH  = Path(__file__).resolve().parents[2] / "data" / "attendance_log.csv"


def _load_sessions() -> list:
    """Load all past sessions. Standardizes to a list of records."""
    if not _SESSIONS_PATH.exists():
        return []
    try:
        with open(_SESSIONS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            if "sessions" in data and isinstance(data["sessions"], list):
                return data["sessions"]
            return [data]
        return []
    except Exception as exc:
        logger.warning("Could not load sessions: %s", exc)
        return []


def _filter_by_date(sessions: list, date_str: Optional[str]) -> list:
    """Filter sessions to only those matching date_str (YYYY-MM-DD)."""
    if not date_str:
        return sessions
    filtered = []
    for s in sessions:
        ts = s.get("first_seen") or s.get("started_at") or s.get("last_seen") or ""
        if ts.startswith(date_str):
            filtered.append(s)
    return filtered


# ---------------------------------------------------------------------------
# GET /api/attendance
# ---------------------------------------------------------------------------

@router.get("")
async def get_attendance(date: Optional[str] = Query(None, description="YYYY-MM-DD filter")):
    """
    Returns attendance session records, optionally filtered by date.
    If no date is provided, returns all sessions.
    """
    sessions = _load_sessions()
    if date:
        sessions = _filter_by_date(sessions, date)
    return {"sessions": sessions, "total": len(sessions), "date_filter": date}


# ---------------------------------------------------------------------------
# GET /api/attendance/export/csv
# ---------------------------------------------------------------------------

@router.get("/export/csv")
async def export_csv(date: Optional[str] = Query(None)):
    """
    Download attendance data as a CSV file.
    Columns: Name, Status, First Seen, Last Seen, Duration (min), Session Date
    """
    sessions = _load_sessions()
    if date:
        sessions = _filter_by_date(sessions, date)

    # Flatten session → per-person rows
    rows = []
    for s in sessions:
        if isinstance(s, dict):
            if "person_name" in s:
                # Direct attendee session record
                first_seen = s.get("first_seen", "")
                rows.append({
                    "Name":           s.get("person_name", ""),
                    "Status":         s.get("status", "PRESENT"),
                    "First Seen":     first_seen,
                    "Last Seen":      s.get("last_seen", ""),
                    "Duration (min)": round(float(s.get("present_minutes", 0.0)), 1),
                    "Session Date":   first_seen[:10] if first_seen else datetime.utcnow().strftime("%Y-%m-%d"),
                })
            elif "persons" in s:
                session_date = (s.get("started_at") or "")[:10]
                for person_name, record in s.get("persons", {}).items():
                    rows.append({
                        "Name":           person_name,
                        "Status":         record.get("status", "PRESENT"),
                        "First Seen":     record.get("first_seen", ""),
                        "Last Seen":      record.get("last_seen", ""),
                        "Duration (min)": round(float(record.get("present_minutes", record.get("active_duration_seconds", 0) / 60)), 1),
                        "Session Date":   session_date,
                    })

    # Write CSV to in-memory buffer
    buf = io.StringIO()
    fieldnames = ["Name", "Status", "First Seen", "Last Seen", "Duration (min)", "Session Date"]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    buf.seek(0)

    filename = f"attendance_{date or datetime.utcnow().strftime('%Y-%m-%d')}.csv"
    return StreamingResponse(
        io.BytesIO(buf.getvalue().encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ---------------------------------------------------------------------------
# GET /api/attendance/export/json
# ---------------------------------------------------------------------------

@router.get("/export/json")
async def export_json(date: Optional[str] = Query(None)):
    """Download attendance data as a JSON file."""
    sessions = _load_sessions()
    if date:
        sessions = _filter_by_date(sessions, date)

    filename = f"attendance_{date or datetime.utcnow().strftime('%Y-%m-%d')}.json"
    content = json.dumps({"sessions": sessions}, indent=2, ensure_ascii=False).encode("utf-8")
    return StreamingResponse(
        io.BytesIO(content),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )

