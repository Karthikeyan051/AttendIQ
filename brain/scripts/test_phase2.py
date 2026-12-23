"""
Phase 2 Automated Unit & Integration Test Suite.
Verifies:
  1. Box persistence when face vanishes (head down / laptop note-taking).
  2. Spatial IoU Suppression (zero duplicate boxes for 1 person).
  3. Dynamic Seat Grid & Bench Anchoring.
  4. Temporary Away Grace Period state machine.
  5. Attendance Session duration tracking and persistence.
  6. Classroom ceiling-corner camera tilt pitch compensation.
"""

import sys
import time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from brain.core.tracker import UnifiedTracker, KalmanBoxTracker, compute_iou, compute_containment
from brain.core.seat_grid import DynamicSeatGrid, DeskSeat, SeatState
from brain.core.session_manager import AttendanceSessionManager
from brain.core.quality import FaceQualityGate
from brain.core.matcher import MatchResult, MatchOutcome
from dataclasses import dataclass


@dataclass
class DummyFace:
    bbox: np.ndarray
    kps: np.ndarray


def test_spatial_iou_duplicate_suppression():
    print("\n--- Test 1: Spatial IoU Duplicate Suppression ---")
    tracker = UnifiedTracker(suppress_iou_thresh=0.35)

    # Box 1 and Box 2 heavily overlap (simulating duplicate detection of same person)
    box1 = np.array([100, 100, 300, 400], dtype=np.float32)
    box2 = np.array([110, 105, 310, 410], dtype=np.float32)

    boxes = [box1, box2]
    suppressed = tracker.suppress_duplicates(boxes)

    assert len(suppressed) == 1, f"Expected 1 merged box, got {len(suppressed)}"
    print(f"✓ Passed: 2 overlapping boxes merged into 1 unified box: {suppressed[0].astype(int).tolist()}")


def test_box_persistence_when_face_vanishes():
    print("\n--- Test 2: Bounding Box Persistence When Face Vanishes ---")
    tracker = UnifiedTracker(max_age=30, min_hits=1)

    person_box = np.array([150, 100, 350, 450], dtype=np.float32)
    face_box = np.array([200, 120, 300, 240], dtype=np.float32)
    dummy_face = DummyFace(bbox=face_box, kps=np.zeros((5, 2)))
    dummy_match = MatchResult(outcome=MatchOutcome.CONFIRMED, matched_name="Karthikeyan", similarity=0.88, margin=0.25)

    t = 1000.0
    # Frame 1: Person visible with confirmed face
    entities1 = tracker.update([person_box], [dummy_face], [dummy_match], current_time=t)
    assert len(entities1) == 1
    assert entities1[0].person_name == "Karthikeyan"
    assert entities1[0].is_confirmed is True
    print("✓ Frame 1: Face recognized as 'Karthikeyan'")

    # Frame 2-5: Student looks down at laptop! Face detector returns 0 faces.
    # Person box is still tracked by upper-body and Kalman filter.
    for f in range(2, 6):
        t += 0.2
        entities = tracker.update([person_box], [], [], current_time=t)
        assert len(entities) == 1, f"Box vanished on frame {f}!"
        assert entities[0].person_name == "Karthikeyan", f"Lost identity on frame {f}!"
        assert entities[0].is_confirmed is True, f"Lost confirmed status on frame {f}!"

    print("✓ Passed: Bounding box and identity 'Karthikeyan' remained 100% active while looking down!")


def test_dynamic_seat_anchoring_and_note_taking():
    print("\n--- Test 3: Dynamic Seat Anchoring & Note-Taking ---")
    tracker = UnifiedTracker(max_age=30, min_hits=1)
    seat_grid = DynamicSeatGrid(dwell_time_sec=2.0, grace_period_sec=5.0)

    person_box = np.array([200, 150, 400, 500], dtype=np.float32)
    face_box = np.array([250, 170, 350, 290], dtype=np.float32)
    dummy_face = DummyFace(bbox=face_box, kps=np.zeros((5, 2)))
    dummy_match = MatchResult(outcome=MatchOutcome.CONFIRMED, matched_name="Karthikeyan", similarity=0.85, margin=0.20)

    t = 2000.0
    # Simulate sitting stationary at desk for 3 seconds (> dwell_time 2.0s)
    for _ in range(15):
        t += 0.2
        entities = tracker.update([person_box], [dummy_face], [dummy_match], current_time=t)
        entities = seat_grid.update(entities, current_time=t)

    active_seats = seat_grid.get_active_seats()
    assert len(active_seats) == 1, f"Expected 1 anchored seat, got {len(active_seats)}"
    seat = active_seats[0]
    assert seat.assigned_person == "Karthikeyan"
    print(f"✓ Seat #{seat.seat_id} successfully anchored to 'Karthikeyan' at {seat.anchor_box.astype(int).tolist()}")

    # Now student puts head down for note-taking on laptop (no face detected)
    for _ in range(10):
        t += 0.2
        entities = tracker.update([person_box], [], [], current_time=t)
        entities = seat_grid.update(entities, current_time=t)

    assert seat.state == SeatState.NOTE_TAKING, f"Expected state NOTE_TAKING, got {seat.state}"
    assert entities[0].seat_id == seat.seat_id
    assert entities[0].person_name == "Karthikeyan"
    print("✓ Passed: Desk state transitioned to NOTE_TAKING and held 'Karthikeyan' attendance!")


def test_away_grace_period():
    print("\n--- Test 4: Temporary Away Grace Period ---")
    seat_grid = DynamicSeatGrid(dwell_time_sec=1.0, grace_period_sec=3.0)

    # Seat pre-anchored
    seat = DeskSeat(
        seat_id=1,
        anchor_box=np.array([200, 150, 400, 500], dtype=np.float32),
        assigned_person="Karthikeyan",
        assigned_track_id=1,
        state=SeatState.ACTIVE,
        first_seated_ts=100.0,
        last_occupied_ts=100.0,
        grace_duration_sec=3.0,
    )
    seat_grid.seats[1] = seat

    # Student walks away (empty entities list)
    t = 100.5
    seat_grid.update([], current_time=t)
    assert seat.state == SeatState.AWAY_GRACE, f"Expected AWAY_GRACE, got {seat.state}"
    print(f"✓ Student stepped away -> seat entered AWAY_GRACE (remaining: {seat.grace_remaining_sec:.1f}s)")

    # 4 seconds later (> grace_duration 3.0s)
    t = 104.5
    seat_grid.update([], current_time=t)
    assert seat.state == SeatState.VACATED, f"Expected VACATED, got {seat.state}"
    print("✓ Passed: Grace period expired after student did not return -> seat VACATED.")


def test_attendance_session_logging(tmp_path="/tmp/sessions_test.json"):
    print("\n--- Test 5: Attendance Session Duration & Persistence ---")
    test_json = Path("data/test_attendance_sessions.json")
    if test_json.exists():
        test_json.unlink()

    manager = AttendanceSessionManager(json_log_path=str(test_json), break_threshold_sec=5.0)

    t = 5000.0
    # Record presence for 10 frames (total 2.0s)
    for _ in range(10):
        t += 0.2
        manager.record_presence("Karthikeyan", confidence=0.88, current_time=t, dt_sec=0.2)

    sess = manager.sessions["Karthikeyan"]
    assert sess.person_name == "Karthikeyan"
    assert abs(sess.total_present_sec - 2.0) < 0.01
    assert sess.status == "PRESENT"

    # Simulate break (no detection for 6 seconds > break_threshold 5.0s)
    t += 6.0
    manager.tick(current_time=t)
    assert sess.status == "ON_BREAK"
    assert sess.break_count == 1

    manager.save_sessions()
    assert test_json.exists()
    print("✓ Passed: Attendance session recorded, break detected, and saved to JSON.")
    if test_json.exists():
        test_json.unlink()


def test_ceiling_corner_pitch_compensation():
    print("\n--- Test 6: Classroom Ceiling-Corner Camera Pitch Compensation ---")
    gate = FaceQualityGate(camera_tilt_deg=25.0, max_pitch_deg=35.0, min_width_px=40, min_laplacian_var=0.0)

    # Dummy landmarks where pitch from downward angle creates vertical nose offset
    # In camera view: nose is lower due to top-down view (downward pitch ~25°)
    # With compensation: (raw_pitch 25° - (25° * 0.5)) = 12.5° which passes comfortably!
    kps = np.array([
        [100, 100],  # left eye
        [140, 100],  # right eye
        [120, 128],  # nose (shifted down by high camera angle)
        [105, 140],  # left mouth
        [135, 140],  # right mouth
    ], dtype=np.float32)

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    bbox = np.array([80, 70, 160, 160], dtype=np.float32)

    res = gate.evaluate(frame, bbox, kps)
    print(f"✓ Quality gate evaluation result: passed={res.passed}, details={res.details}")
    assert res.passed is True, f"Failed pitch check: {res.reason}"
    print("✓ Passed: Downward ceiling angle pitch compensated successfully!")


def main():
    print("============================================================")
    print(" Phase 2 Classroom Ceiling-Corner Integration Test Suite")
    print("============================================================")
    test_spatial_iou_duplicate_suppression()
    test_box_persistence_when_face_vanishes()
    test_dynamic_seat_anchoring_and_note_taking()
    test_away_grace_period()
    test_attendance_session_logging()
    test_ceiling_corner_pitch_compensation()
    print("\n============================================================")
    print(" ALL 6 PHASE 2 INTEGRATION TESTS PASSED PERFECTLY! [100%]")
    print("============================================================\n")


if __name__ == "__main__":
    main()
