"""
Attendance Session State Machine & Duration Manager.
Tracks:
  - First Seen Time (session start)
  - Last Seen Time
  - Total Present Duration (minutes/hours)
  - Break Durations and Count
  - Attendance Status (PRESENT, ON_BREAK, COMPLETED)
Persists session metrics to JSON and PostgreSQL database.
"""

from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Any
from pathlib import Path
import json
import time
from datetime import datetime


@dataclass
class AttendeeSession:
    person_name: str
    first_seen_ts: float
    last_seen_ts: float
    total_present_sec: float = 0.0
    total_break_sec: float = 0.0
    break_count: int = 0
    status: str = "PRESENT"       # "PRESENT", "ON_BREAK", "COMPLETED"
    last_break_start_ts: float = 0.0
    confidence_avg: float = 0.0
    detection_count: int = 0

    @property
    def first_seen_iso(self) -> str:
        return datetime.fromtimestamp(self.first_seen_ts).strftime("%Y-%m-%d %H:%M:%S")

    @property
    def last_seen_iso(self) -> str:
        return datetime.fromtimestamp(self.last_seen_ts).strftime("%Y-%m-%d %H:%M:%S")

    @property
    def total_present_min(self) -> float:
        return self.total_present_sec / 60.0

    @property
    def total_break_min(self) -> float:
        return self.total_break_sec / 60.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "person_name": self.person_name,
            "status": self.status,
            "first_seen": self.first_seen_iso,
            "last_seen": self.last_seen_iso,
            "present_minutes": round(self.total_present_min, 1),
            "break_minutes": round(self.total_break_min, 1),
            "break_count": self.break_count,
            "detection_count": self.detection_count,
            "confidence_avg": round(self.confidence_avg, 3),
        }


class AttendanceSessionManager:
    """
    Manages continuous live attendance records for all detected persons.
    """

    def __init__(
        self,
        json_log_path: str = "data/attendance_sessions.json",
        break_threshold_sec: float = 20.0,   # Seconds without detection before declared "ON_BREAK"
        db_store: Optional[Any] = None,
    ):
        self.json_log_path = Path(json_log_path)
        self.json_log_path.parent.mkdir(parents=True, exist_ok=True)
        self.break_threshold_sec = break_threshold_sec
        self.db_store = db_store

        self.sessions: Dict[str, AttendeeSession] = {}
        self.last_save_ts = 0.0
        self._load_existing()

    def _load_existing(self):
        """Loads previous session snapshot if available."""
        if self.json_log_path.exists():
            try:
                with open(self.json_log_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for item in data.get("sessions", []):
                        name = item.get("person_name")
                        if name:
                            # Re-create session object
                            self.sessions[name] = AttendeeSession(
                                person_name=name,
                                first_seen_ts=time.time() - (item.get("present_minutes", 0) * 60),
                                last_seen_ts=time.time(),
                                total_present_sec=item.get("present_minutes", 0) * 60,
                                total_break_sec=item.get("break_minutes", 0) * 60,
                                break_count=item.get("break_count", 0),
                                status="COMPLETED",
                                detection_count=item.get("detection_count", 0),
                                confidence_avg=item.get("confidence_avg", 0.0),
                            )
            except Exception:
                pass

    def record_presence(self, person_name: str, confidence: float, current_time: float = 0.0, dt_sec: float = 0.2):
        """
        Called when a person is confirmed present in a frame.
        """
        if current_time <= 0:
            current_time = time.time()

        if person_name not in self.sessions:
            # First time seen!
            sess = AttendeeSession(
                person_name=person_name,
                first_seen_ts=current_time,
                last_seen_ts=current_time,
                total_present_sec=dt_sec,
                status="PRESENT",
                confidence_avg=confidence,
                detection_count=1,
            )
            self.sessions[person_name] = sess
        else:
            sess = self.sessions[person_name]

            # If returning from break
            if sess.status == "ON_BREAK":
                break_duration = current_time - sess.last_break_start_ts
                sess.total_break_sec += max(0.0, break_duration)
                sess.status = "PRESENT"

            # Update presence time and moving average confidence
            sess.total_present_sec += dt_sec
            sess.last_seen_ts = current_time
            sess.detection_count += 1
            sess.confidence_avg = (sess.confidence_avg * 0.95) + (confidence * 0.05)

    def tick(self, current_time: float = 0.0):
        """
        Periodic tick to check for students who stepped away or took breaks.
        """
        if current_time <= 0:
            current_time = time.time()

        for sess in self.sessions.values():
            if sess.status == "PRESENT":
                gap = current_time - sess.last_seen_ts
                if gap > self.break_threshold_sec:
                    sess.status = "ON_BREAK"
                    sess.break_count += 1
                    sess.last_break_start_ts = current_time

        # Save to disk every 5 seconds
        if current_time - self.last_save_ts > 5.0:
            self.save_sessions()
            self.last_save_ts = current_time

    def save_sessions(self):
        """Saves current sessions to JSON."""
        data = {
            "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "total_attendees": len(self.sessions),
            "sessions": [s.to_dict() for s in self.sessions.values()],
        }
        with open(self.json_log_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def get_summary_text(self) -> str:
        """Returns one-line summary for dashboard."""
        present = sum(1 for s in self.sessions.values() if s.status == "PRESENT")
        on_break = sum(1 for s in self.sessions.values() if s.status == "ON_BREAK")
        return f"Present: {present} | Break: {on_break} | Total: {len(self.sessions)}"

