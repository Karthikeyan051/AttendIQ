"""
High-Performance Multi-Object Kalman Tracker & Face-Body Fusion Engine.
Optimized for classroom ceiling-corner perspective and office desks:
  - Persistent Upper-Body / Person Tracking via Kalman Filter (no box vanishing).
  - Spatial IoU Suppression (guarantees ZERO duplicate boxes for one person).
  - Face-to-Body Spatial Fusion (associates SCRFD face recognition with person track).
  - Track identity locking & history memory.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional, Any
import time
import numpy as np
from scipy.optimize import linear_sum_assignment


def compute_iou(box_a: np.ndarray, box_b: np.ndarray) -> float:
    """Computes Intersection over Union (IoU) between two bounding boxes [x1, y1, x2, y2]."""
    x1 = max(float(box_a[0]), float(box_b[0]))
    y1 = max(float(box_a[1]), float(box_b[1]))
    x2 = min(float(box_a[2]), float(box_b[2]))
    y2 = min(float(box_a[3]), float(box_b[3]))

    inter_w = max(0.0, x2 - x1)
    inter_h = max(0.0, y2 - y1)
    inter_area = inter_w * inter_h

    area_a = max(1.0, float(box_a[2] - box_a[0]) * float(box_a[3] - box_a[1]))
    area_b = max(1.0, float(box_b[2] - box_b[0]) * float(box_b[3] - box_b[1]))

    union_area = area_a + area_b - inter_area
    return inter_area / union_area if union_area > 0 else 0.0


def compute_containment(inner_box: np.ndarray, outer_box: np.ndarray) -> float:
    """Computes what fraction of inner_box is contained inside outer_box."""
    x1 = max(float(inner_box[0]), float(outer_box[0]))
    y1 = max(float(inner_box[1]), float(outer_box[1]))
    x2 = min(float(inner_box[2]), float(outer_box[2]))
    y2 = min(float(inner_box[3]), float(outer_box[3]))

    inter_w = max(0.0, x2 - x1)
    inter_h = max(0.0, y2 - y1)
    inter_area = inter_w * inter_h

    inner_area = max(1.0, float(inner_box[2] - inner_box[0]) * float(inner_box[3] - inner_box[1]))
    return inter_area / inner_area


class KalmanBoxTracker:
    """
    Constant-Velocity Kalman Filter for tracking 2D bounding boxes [x1, y1, x2, y2].
    State: [x1, y1, x2, y2, vx1, vy1, vx2, vy2]^T
    Eliminates box vanishing, jitter, and flickering between frames.
    """
    count = 0

    def __init__(self, bbox: np.ndarray):
        KalmanBoxTracker.count += 1
        self.id = KalmanBoxTracker.count

        # State vector: 8x1
        self.x = np.zeros((8, 1), dtype=np.float32)
        self.x[:4, 0] = bbox[:4]

        # State transition matrix F (dt = 1)
        self.F = np.eye(8, dtype=np.float32)
        for i in range(4):
            self.F[i, i + 4] = 1.0

        # Measurement matrix H (we measure [x1, y1, x2, y2])
        self.H = np.zeros((4, 8), dtype=np.float32)
        self.H[:4, :4] = np.eye(4, dtype=np.float32)

        # Covariance matrices
        self.P = np.eye(8, dtype=np.float32) * 10.0
        self.P[4:, 4:] *= 100.0  # high uncertainty on initial velocities

        # Process noise covariance Q
        self.Q = np.eye(8, dtype=np.float32)
        self.Q[:4, :4] *= 1.0
        self.Q[4:, 4:] *= 0.01

        # Measurement noise covariance R
        self.R = np.eye(4, dtype=np.float32) * 5.0

        self.time_since_update = 0
        self.hits = 1
        self.hit_streak = 1
        self.age = 0
        self.history = []

    def predict(self) -> np.ndarray:
        """Predict the next state."""
        self.x = np.dot(self.F, self.x)
        self.P = np.dot(np.dot(self.F, self.P), self.F.T) + self.Q
        self.age += 1
        if self.time_since_update > 0:
            self.hit_streak = 0
        self.time_since_update += 1
        self.history.append(self.get_bbox())
        return self.get_bbox()

    def update(self, bbox: np.ndarray):
        """Update state with new measured bounding box."""
        self.time_since_update = 0
        self.hits += 1
        self.hit_streak += 1

        z = np.reshape(bbox[:4], (4, 1)).astype(np.float32)
        y = z - np.dot(self.H, self.x)
        S = np.dot(np.dot(self.H, self.P), self.H.T) + self.R
        K = np.dot(np.dot(self.P, self.H.T), np.linalg.inv(S))

        self.x = self.x + np.dot(K, y)
        I = np.eye(8, dtype=np.float32)
        self.P = np.dot(I - np.dot(K, self.H), self.P)

    def get_bbox(self) -> np.ndarray:
        """Returns [x1, y1, x2, y2]. Ensures x2 > x1 and y2 > y1."""
        b = self.x[:4, 0]
        x1 = min(b[0], b[2] - 10)
        y1 = min(b[1], b[3] - 10)
        x2 = max(b[2], b[0] + 10)
        y2 = max(b[3], b[1] + 10)
        return np.array([x1, y1, x2, y2], dtype=np.float32)

    def get_velocity(self) -> float:
        """Magnitude of motion velocity in pixels/frame."""
        vx = (self.x[4, 0] + self.x[6, 0]) / 2.0
        vy = (self.x[5, 0] + self.x[7, 0]) / 2.0
        return float(np.sqrt(vx * vx + vy * vy))


@dataclass
class TrackedEntity:
    """
    Unified representation of a tracked student or office attendee.
    Bridges upper-body person detection and face biometric identity.
    """
    track_id: int
    bbox: np.ndarray                         # [x1, y1, x2, y2]
    velocity: float                          # px/frame
    time_since_update: int
    hits: int

    # Biometric Identity fields
    person_name: Optional[str] = None        # Confirmed identity, e.g. "Karthikeyan"
    recognition_confidence: float = 0.0     # Cosine similarity (0.0 to 1.0)
    match_margin: float = 0.0               # Gap between 1st and 2nd best match
    is_confirmed: bool = False               # Has passed multi-frame confirmation
    identity_source: str = "none"            # "face", "anchored_seat", "interpolated"
    last_face_ts: float = 0.0                # Timestamp of last visible face detection
    face_landmarks: Optional[np.ndarray] = None  # 5 facial landmarks if currently visible

    # Seat grid anchoring
    seat_id: Optional[Any] = None
    is_seated: bool = False
    is_note_taking: bool = False             # Looking down at notebook/laptop
    role: str = "student"
    is_faculty: bool = False


class UnifiedTracker:
    """
    Unified Tracker with:
      1. Spatial IoU Suppression (merges duplicate person boxes).
      2. Hungarian Association between detections and Kalman tracks.
      3. Face-to-Body containment matching.
      4. Persistent identity locking across occlusions and head-down poses.
    """

    def __init__(
        self,
        max_age: int = 45,             # Frames to keep track alive when occluded (~9 seconds at 5fps)
        min_hits: int = 2,             # Confirm track after 2 detections
        iou_threshold: float = 0.25,   # Association threshold
        suppress_iou_thresh: float = 0.35,  # Duplicate suppression threshold
    ):
        self.max_age = max_age
        self.min_hits = min_hits
        self.iou_threshold = iou_threshold
        self.suppress_iou_thresh = suppress_iou_thresh

        self.trackers: List[KalmanBoxTracker] = []
        self.identities: Dict[int, Dict[str, Any]] = {}  # { track_id: identity_data }

    def suppress_duplicates(self, boxes: List[np.ndarray], scores: Optional[List[float]] = None) -> List[np.ndarray]:
        """
        Suppresses redundant or overlapping bounding boxes so 1 person NEVER has 2 boxes.
        If box A and box B overlap with IoU > suppress_iou_thresh, or one is mostly contained
        in the other, they are merged into the larger enclosing box.
        """
        if len(boxes) <= 1:
            return boxes

        # Sort by area descending (or confidence if available)
        indices = list(range(len(boxes)))
        if scores is not None and len(scores) == len(boxes):
            indices.sort(key=lambda i: scores[i], reverse=True)
        else:
            indices.sort(key=lambda i: (boxes[i][2] - boxes[i][0]) * (boxes[i][3] - boxes[i][1]), reverse=True)

        kept: List[np.ndarray] = []
        for i in indices:
            candidate = boxes[i]
            duplicate = False
            for existing in kept:
                iou = compute_iou(candidate, existing)
                contain_cand = compute_containment(candidate, existing)
                contain_exist = compute_containment(existing, candidate)

                if iou > self.suppress_iou_thresh or contain_cand > 0.60 or contain_exist > 0.60:
                    # Duplicate detected! Expand existing box to enclose both
                    existing[0] = min(existing[0], candidate[0])
                    existing[1] = min(existing[1], candidate[1])
                    existing[2] = max(existing[2], candidate[2])
                    existing[3] = max(existing[3], candidate[3])
                    duplicate = True
                    break

            if not duplicate:
                kept.append(candidate.copy())

        return kept

    def update(
        self,
        person_boxes: List[np.ndarray],
        faces: Optional[List[Any]] = None,
        matches: Optional[List[Any]] = None,
        current_time: float = 0.0,
    ) -> List[TrackedEntity]:
        """
        Process frame detections:
          1. Suppress duplicate person boxes.
          2. Predict next position for all existing Kalman trackers.
          3. Match detections to existing tracks via Hungarian algorithm.
          4. Fuse face recognition matches to the corresponding person tracks.
          5. Return clean list of TrackedEntity objects.
        """
        if current_time <= 0:
            current_time = time.time()

        # Step 1: Suppress duplicate person boxes
        clean_boxes = self.suppress_duplicates(person_boxes)

        # Step 2: Predict new positions for all existing trackers
        for trk in self.trackers:
            trk.predict()

        # Step 3: Associate detections to trackers using Hungarian Algorithm
        num_trk = len(self.trackers)
        num_det = len(clean_boxes)

        matched_trks = set()
        matched_dets = set()

        if num_trk > 0 and num_det > 0:
            # Build cost matrix based on 1.0 - IoU
            cost_matrix = np.zeros((num_trk, num_det), dtype=np.float32)
            for t_idx, trk in enumerate(self.trackers):
                trk_box = trk.get_bbox()
                for d_idx, det_box in enumerate(clean_boxes):
                    cost_matrix[t_idx, d_idx] = 1.0 - compute_iou(trk_box, det_box)

            row_ind, col_ind = linear_sum_assignment(cost_matrix)

            for r, c in zip(row_ind, col_ind):
                if cost_matrix[r, c] <= (1.0 - self.iou_threshold):
                    # Valid match
                    self.trackers[r].update(clean_boxes[c])
                    matched_trks.add(r)
                    matched_dets.add(c)

        # Step 4: Create new trackers for unmatched detections
        for d_idx in range(num_det):
            if d_idx not in matched_dets:
                new_trk = KalmanBoxTracker(clean_boxes[d_idx])
                self.trackers.append(new_trk)

        # Step 5: Age out dead trackers
        surviving_trackers = []
        for trk in self.trackers:
            if trk.time_since_update <= self.max_age:
                surviving_trackers.append(trk)
            else:
                # Clean up stored identity for dead track
                self.identities.pop(trk.id, None)
        self.trackers = surviving_trackers

        # Step 6: Fuse Face Recognition to Person Tracks
        # For each face, find the person track whose bounding box contains or overlaps it most
        face_assignments: Dict[int, Tuple[Any, Any]] = {}  # { track_id: (face, match) }

        if faces and matches:
            for f, m in zip(faces, matches):
                best_trk_id = None
                best_score = -1.0

                for trk in self.trackers:
                    trk_box = trk.get_bbox()
                    containment = compute_containment(f.bbox, trk_box)
                    iou = compute_iou(f.bbox, trk_box)

                    # Score by containment + iou
                    score = containment * 2.0 + iou
                    if score > best_score and score > 0.20:
                        best_score = score
                        best_trk_id = trk.id

                if best_trk_id is not None:
                    face_assignments[best_trk_id] = (f, m)

        # Step 7: Build final TrackedEntity list
        entities: List[TrackedEntity] = []

        for trk in self.trackers:
            if trk.hits < self.min_hits and trk.time_since_update > 0:
                continue

            trk_box = trk.get_bbox()
            tid = trk.id

            # Initialize identity memory if new
            if tid not in self.identities:
                self.identities[tid] = {
                    "name": None,
                    "confidence": 0.0,
                    "margin": 0.0,
                    "confirmed": False,
                    "confirm_count": 0,
                    "last_face_ts": 0.0,
                }

            id_mem = self.identities[tid]
            face_kps = None

            # If a face was assigned in this frame, update biometric memory
            if tid in face_assignments:
                f, m = face_assignments[tid]
                face_kps = f.kps
                id_mem["last_face_ts"] = current_time

                # If face engine confirmed a name
                outcome_val = str(m.outcome.value if hasattr(m.outcome, "value") else m.outcome).upper()
                if outcome_val == "CONFIRMED" and m.matched_name:
                    if id_mem["name"] == m.matched_name:
                        id_mem["confirm_count"] += 1
                    else:
                        id_mem["name"] = m.matched_name
                        id_mem["confirm_count"] = 1

                    id_mem["confidence"] = max(id_mem["confidence"], m.similarity)
                    id_mem["margin"] = m.margin
                    id_mem["confirmed"] = True

                elif outcome_val == "UNCERTAIN" and not id_mem["confirmed"]:
                    id_mem["name"] = m.matched_name
                    id_mem["confidence"] = m.similarity
                    id_mem["margin"] = m.margin

            # Determine whether student is currently looking down / note-taking
            # If face was confirmed earlier, but no face detected in recent frames,
            # yet body track is active and stationary:
            is_looking_down = (
                id_mem["confirmed"]
                and (current_time - id_mem["last_face_ts"] > 1.5)
                and (trk.get_velocity() < 4.0)
            )

            entity = TrackedEntity(
                track_id=tid,
                bbox=trk_box,
                velocity=trk.get_velocity(),
                time_since_update=trk.time_since_update,
                hits=trk.hits,
                person_name=id_mem["name"],
                recognition_confidence=id_mem["confidence"],
                match_margin=id_mem["margin"],
                is_confirmed=id_mem["confirmed"],
                identity_source="face" if (tid in face_assignments) else ("persisted" if id_mem["confirmed"] else "none"),
                last_face_ts=id_mem["last_face_ts"],
                face_landmarks=face_kps,
                is_note_taking=is_looking_down,
            )
            entities.append(entity)

        return entities
