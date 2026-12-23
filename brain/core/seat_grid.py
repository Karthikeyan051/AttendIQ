"""
Dynamic Desk Grid & Bench Anchoring System.
Optimized for classroom benches and office workstations:
  - Detects stationary students/employees (v ≈ 0 for > dwell threshold) and anchors seat coordinates.
  - Enforces 1-person = 1-seat exclusivity (never creates duplicate seats for the same person).
  - Handles seated movement tolerance (leaning forward, shifting, stretching).
  - Handles Temporary Away Grace Period (e.g. 2 minutes to stretch or whiteboard).
  - Automatically suppresses away-grace boxes if the person is currently present elsewhere in the room.
"""

from dataclasses import dataclass
from typing import List, Dict, Optional, Set, Any, Union
import time
import numpy as np
from brain.core.tracker import TrackedEntity, compute_iou, compute_containment


@dataclass
class SeatState:
    ACTIVE = "ACTIVE"              # Person present and visible
    NOTE_TAKING = "NOTE_TAKING"    # Head down writing or working on laptop
    AWAY_GRACE = "AWAY_GRACE"      # Briefly stepped away (grace timer running)
    VACATED = "VACATED"            # Person left permanently; seat freed


@dataclass
class DeskSeat:
    seat_id: Any
    anchor_box: np.ndarray                 # [x1, y1, x2, y2]
    assigned_person: str                   # e.g. "Karthikeyan"
    assigned_track_id: int
    state: str = SeatState.ACTIVE
    first_seated_ts: float = 0.0           # Timestamp when seat anchored
    last_occupied_ts: float = 0.0          # Last time person was physically in seat
    last_face_ts: float = 0.0              # Last time face was confirmed
    grace_duration_sec: float = 120.0      # 2 minutes grace period
    confidence: float = 0.0

    @property
    def grace_remaining_sec(self) -> float:
        if self.state != SeatState.AWAY_GRACE:
            return 0.0
        elapsed = time.time() - self.last_occupied_ts
        return max(0.0, self.grace_duration_sec - elapsed)

    @property
    def seated_duration_min(self) -> float:
        if self.first_seated_ts <= 0:
            return 0.0
        return (time.time() - self.first_seated_ts) / 60.0


def is_box_at_seat(box: np.ndarray, seat_box: np.ndarray, iou_thresh: float = 0.20) -> bool:
    """
    Checks if a bounding box corresponds to a seated position.
    Accounts for leaning forward, stretching, and shifting at the desk.
    """
    iou = compute_iou(box, seat_box)
    if iou >= iou_thresh:
        return True

    contain_a = compute_containment(box, seat_box)
    contain_b = compute_containment(seat_box, box)
    if max(contain_a, contain_b) >= 0.30:
        return True

    # Center-distance tolerance check
    bx1, by1, bx2, by2 = box[:4]
    sx1, sy1, sx2, sy2 = seat_box[:4]

    bc_x = (bx1 + bx2) / 2.0
    bc_y = (by1 + by2) / 2.0
    sc_x = (sx1 + sx2) / 2.0
    sc_y = (sy1 + sy2) / 2.0

    sw = max(10.0, sx2 - sx1)
    sh = max(10.0, sy2 - sy1)

    dx = abs(bc_x - sc_x) / sw
    dy = abs(bc_y - sc_y) / sh

    # If center is within 55% horizontal and 65% vertical of desk box
    return dx < 0.55 and dy < 0.65


class DynamicSeatGrid:
    """
    Manages physical classroom / office seat anchoring with strict 1-person-per-seat exclusivity.
    """

    def __init__(
        self,
        dwell_time_sec: float = 8.0,       # Stationary seconds required to anchor a seat
        grace_period_sec: float = 120.0,   # Seconds to hold seat when student walks away
        seat_overlap_thresh: float = 0.25, # IoU threshold to consider a track at the seat
        velocity_threshold: float = 4.0,   # Maximum velocity to be considered stationary
    ):
        self.dwell_time_sec = dwell_time_sec
        self.grace_period_sec = grace_period_sec
        self.seat_overlap_thresh = seat_overlap_thresh
        self.velocity_threshold = velocity_threshold

        self.seats: Dict[int, DeskSeat] = {}  # { seat_id: DeskSeat }
        self.stationary_timers: Dict[int, float] = {}  # { track_id: stationary_start_ts }
        self.next_seat_id = 1

    def update(self, entities: List[TrackedEntity], current_time: float = 0.0) -> List[TrackedEntity]:
        """
        Updates seat assignments and applies seat anchoring to tracked entities.
        """
        if current_time <= 0:
            current_time = time.time()

        matched_seat_ids = set()

        # Step 0: Anchor faculty/staff to Dais / Podium (never in student benches)
        for entity in entities:
            if getattr(entity, "is_faculty", False) or getattr(entity, "role", "") == "staff":
                entity.seat_id = "PODIUM"
                entity.is_seated = True

        # Step 1: Match existing seats to active student entities
        for entity in entities:
            if getattr(entity, "is_faculty", False) or getattr(entity, "role", "") == "staff":
                continue  # Staff are never placed in student benches!
            # Check 1A: Does this person ALREADY have a seat assigned to their name?
            matching_seat: Optional[DeskSeat] = None

            if entity.person_name and entity.is_confirmed:
                for seat in self.seats.values():
                    if seat.state != SeatState.VACATED and seat.assigned_person == entity.person_name:
                        matching_seat = seat
                        break

            # Check 1B: If no name-match, find seat by spatial overlap
            if matching_seat is None:
                best_iou = 0.0
                for seat in self.seats.values():
                    if seat.state == SeatState.VACATED or seat.seat_id in matched_seat_ids:
                        continue
                    if is_box_at_seat(entity.bbox, seat.anchor_box, iou_thresh=self.seat_overlap_thresh):
                        iou = compute_iou(entity.bbox, seat.anchor_box)
                        if iou >= best_iou:
                            best_iou = iou
                            matching_seat = seat

            if matching_seat is not None:
                # Entity is at matching_seat
                matched_seat_ids.add(matching_seat.seat_id)
                matching_seat.last_occupied_ts = current_time
                matching_seat.assigned_track_id = entity.track_id

                # Smoothly update anchor box to follow subtle posture shifts
                matching_seat.anchor_box = 0.85 * matching_seat.anchor_box + 0.15 * entity.bbox

                # Update state
                if entity.last_face_ts > 0 and (current_time - entity.last_face_ts < 2.0):
                    matching_seat.state = SeatState.ACTIVE
                    matching_seat.last_face_ts = entity.last_face_ts
                    if entity.person_name and entity.is_confirmed:
                        matching_seat.assigned_person = entity.person_name
                        matching_seat.confidence = entity.recognition_confidence
                else:
                    matching_seat.state = SeatState.NOTE_TAKING

                # Apply seat identity back to entity if needed
                entity.seat_id = matching_seat.seat_id
                entity.is_seated = True
                if not entity.is_confirmed and matching_seat.assigned_person:
                    entity.person_name = matching_seat.assigned_person
                    entity.recognition_confidence = matching_seat.confidence
                    entity.is_confirmed = True
                    entity.identity_source = "anchored_seat"
                    entity.is_note_taking = (matching_seat.state == SeatState.NOTE_TAKING)

            else:
                # Step 2: Track stationary dwell time to discover NEW seats
                if entity.velocity < self.velocity_threshold:
                    if entity.track_id not in self.stationary_timers:
                        self.stationary_timers[entity.track_id] = current_time
                    else:
                        dwell = current_time - self.stationary_timers[entity.track_id]
                        # Create new seat ONLY if person is confirmed AND doesn't already have a seat
                        if dwell >= self.dwell_time_sec and entity.person_name and entity.is_confirmed:
                            # Verify this person doesn't already have any active seat
                            already_has_seat = any(
                                s.state != SeatState.VACATED and s.assigned_person == entity.person_name
                                for s in self.seats.values()
                            )
                            if not already_has_seat:
                                new_seat_id = self.next_seat_id
                                self.next_seat_id += 1
                                new_seat = DeskSeat(
                                    seat_id=new_seat_id,
                                    anchor_box=entity.bbox.copy(),
                                    assigned_person=entity.person_name,
                                    assigned_track_id=entity.track_id,
                                    state=SeatState.ACTIVE,
                                    first_seated_ts=current_time,
                                    last_occupied_ts=current_time,
                                    last_face_ts=entity.last_face_ts or current_time,
                                    grace_duration_sec=self.grace_period_sec,
                                    confidence=entity.recognition_confidence,
                                    )
                                self.seats[new_seat_id] = new_seat
                                entity.seat_id = new_seat_id
                                entity.is_seated = True
                                matched_seat_ids.add(new_seat_id)
                else:
                    self.stationary_timers.pop(entity.track_id, None)

        # Step 3: Handle seats that were NOT matched to any active track this frame
        present_names = {e.person_name for e in entities if e.person_name and e.is_confirmed}

        for seat_id, seat in list(self.seats.items()):
            if seat_id not in matched_seat_ids:
                # If this person is actively present somewhere else in the room,
                # immediately vacate this old seat (never keep an "away" ghost for an active person!)
                if seat.assigned_person in present_names:
                    seat.state = SeatState.VACATED
                elif seat.state in [SeatState.ACTIVE, SeatState.NOTE_TAKING]:
                    seat.state = SeatState.AWAY_GRACE
                elif seat.state == SeatState.AWAY_GRACE:
                    if seat.grace_remaining_sec <= 0:
                        seat.state = SeatState.VACATED

        return entities

    def get_active_seats(self) -> List[DeskSeat]:
        """Returns list of currently active seats (ACTIVE or NOTE_TAKING)."""
        return [s for s in self.seats.values() if s.state in [SeatState.ACTIVE, SeatState.NOTE_TAKING]]

    def get_away_grace_seats(self, present_names: Optional[Set[str]] = None) -> List[DeskSeat]:
        """
        Returns list of seats in AWAY_GRACE state, strictly filtering out
        any seat belonging to a person who is currently PRESENT in the frame!
        """
        if present_names is None:
            present_names = set()
        return [
            s for s in self.seats.values()
            if s.state == SeatState.AWAY_GRACE and s.assigned_person not in present_names
        ]
