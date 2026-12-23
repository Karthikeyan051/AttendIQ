"""
Background pipeline runner for the AI Attendance backend.

Runs the full CV2/AI pipeline (YOLO + InsightFace + Kalman tracking +
seat grid + session manager) in a dedicated daemon thread so the FastAPI
event loop is never blocked.

Thread → async bridge
─────────────────────
The pipeline thread encodes each annotated frame as JPEG and places a
(frame_jpg, entities_json) tuple on a thread-safe asyncio.Queue.  A
companion async coroutine (started by main.py) drains that queue and
calls ws_manager.broadcast_frame() — keeping all socket I/O on the
event loop.

Shared state
────────────
`shared_state` is a plain dict guarded only by the GIL (all writes are
atomic at the dict-entry level).  Routers read it for the REST API
responses.

Overlay modes
─────────────
  "box"       → filled cv2.rectangle (original behaviour)
  "brackets"  → four corner L-shapes (new default)
  "silhouette"→ placeholder, falls back to brackets
"""

import sys
import time
import json
import queue
import logging
import threading
import warnings
from pathlib import Path
from datetime import datetime
from typing import TYPE_CHECKING, Optional, Tuple

import cv2
import numpy as np
import yaml

warnings.filterwarnings("ignore")

# ── project root on sys.path so brain.* imports work ──────────────────────
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import brain.core.cuda_init  # noqa: F401  — initialises ONNX/CUDA providers
from brain.sources.video_source import WebcamSource, FileSource
from brain.core.detector import FaceEngine
from brain.core.quality import FaceQualityGate
from brain.core.matcher import FaceMatcher, get_store
from brain.core.tracker import UnifiedTracker, TrackedEntity
from brain.core.seat_grid import DynamicSeatGrid, DeskSeat, SeatState
from brain.core.session_manager import AttendanceSessionManager
from brain.core.yolo_detector import YoloDetector

if TYPE_CHECKING:
    from backend.ws_manager import WSManager

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Drawing helpers
# ---------------------------------------------------------------------------

# BGR colour palette
_COLOURS = {
    "confirmed":  (0, 225, 0),      # bright green
    "desk":       (230, 190, 0),    # cyan/teal
    "uncertain":  (0, 215, 255),    # amber/gold
    "unknown":    (0, 0, 240),      # red
    "grace":      (200, 100, 255),  # purple
}

# Hex palette for JSON/REST (matches CSS tailwind colours)
_HEX_COLOURS = {
    "confirmed":  "#22c55e",
    "desk":       "#06b6d4",
    "uncertain":  "#f59e0b",
    "unknown":    "#ef4444",
    "grace":      "#a855f7",
}


def draw_entity_brackets(
    frame: np.ndarray,
    x1: int, y1: int, x2: int, y2: int,
    color: tuple,
    thickness: int = 2,
    length: int = 20,
) -> None:
    """
    Draw four corner L-shapes instead of a full rectangle.
    Gives a modern HUD / tactical-display aesthetic.
    """
    # Top-left
    cv2.line(frame, (x1, y1), (x1 + length, y1), color, thickness)
    cv2.line(frame, (x1, y1), (x1, y1 + length), color, thickness)
    # Top-right
    cv2.line(frame, (x2, y1), (x2 - length, y1), color, thickness)
    cv2.line(frame, (x2, y1), (x2, y1 + length), color, thickness)
    # Bottom-left
    cv2.line(frame, (x1, y2), (x1 + length, y2), color, thickness)
    cv2.line(frame, (x1, y2), (x1, y2 - length), color, thickness)
    # Bottom-right
    cv2.line(frame, (x2, y2), (x2 - length, y2), color, thickness)
    cv2.line(frame, (x2, y2), (x2, y2 - length), color, thickness)


def _entity_visual_state(entity: TrackedEntity, seat: DeskSeat | None) -> str:
    """Return one of: confirmed, desk, uncertain, unknown."""
    if entity.is_confirmed and entity.person_name:
        if entity.is_note_taking or (seat and seat.state == SeatState.NOTE_TAKING):
            return "desk"
        return "confirmed"
    if entity.person_name and not entity.is_confirmed:
        return "uncertain"
    return "unknown"


def draw_entity_on_frame(
    frame: np.ndarray,
    entity: TrackedEntity,
    seat: DeskSeat | None,
    overlay_mode: str,
) -> None:
    """
    Render one entity on the display frame according to the current
    overlay_mode.  Adds a text badge above (or inside) the bounding box.
    """
    x1, y1, x2, y2 = entity.bbox.astype(int)
    h_frame, w_frame = frame.shape[:2]
    x1 = max(0, min(w_frame - 1, x1))
    y1 = max(0, min(h_frame - 1, y1))
    x2 = max(0, min(w_frame - 1, x2))
    y2 = max(0, min(h_frame - 1, y2))
    if x2 <= x1 or y2 <= y1:
        return

    state = _entity_visual_state(entity, seat)
    color = _COLOURS[state]

    # ── Draw bounding shape ──────────────────────────────────────────────
    if overlay_mode == "box":
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
    else:
        # "brackets" or "silhouette" (silhouette falls back to brackets)
        draw_entity_brackets(frame, x1, y1, x2, y2, color)

    # ── Build label text ─────────────────────────────────────────────────
    if state == "confirmed":
        seat_tag = f"[#{entity.seat_id}] " if entity.seat_id else ""
        conf_pct = int(entity.recognition_confidence * 100)
        label = f"{seat_tag}{entity.person_name} ({conf_pct}%)"
    elif state == "desk":
        seat_tag = f"[#{entity.seat_id}] " if entity.seat_id else ""
        label = f"{seat_tag}{entity.person_name} (Desk)"
    elif state == "uncertain":
        label = f"? {entity.person_name} ({int(entity.recognition_confidence * 100)}%)"
    else:
        label = "Unknown"

    # ── Draw label badge ─────────────────────────────────────────────────
    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = 0.52
    (text_w, text_h), _ = cv2.getTextSize(label, font, font_scale, 1)

    bar_h = 44
    if y1 < bar_h + text_h + 10:
        badge_y1 = max(bar_h + 2, y1)
        badge_y2 = badge_y1 + text_h + 8
        text_y = badge_y1 + text_h + 3
    else:
        badge_y1 = max(0, y1 - text_h - 10)
        badge_y2 = y1
        text_y = y1 - 6

    badge_x2 = min(w_frame, x1 + text_w + 12)
    cv2.rectangle(frame, (x1, badge_y1), (badge_x2, badge_y2), color, -1)
    text_color = (0, 0, 0)  # dark text on coloured badge
    cv2.putText(frame, label, (x1 + 6, text_y), font, font_scale, text_color, 1, cv2.LINE_AA)


def draw_hud(
    frame: np.ndarray,
    fps: float,
    present: int,
    desks: int,
    total: int,
    app_mode: str,
    session_active: bool,
) -> None:
    """Draw the top HUD banner with live stats."""
    h, w = frame.shape[:2]
    cv2.rectangle(frame, (0, 0), (w, 44), (20, 20, 20), -1)
    mode_tag = "COLLEGE" if app_mode == "college" else "OFFICE"
    sess_tag = " [SESSION]" if session_active else ""
    hud_text = (
        f"FPS:{fps:.1f}  Present:{present}  Desks:{desks}  "
        f"Total:{total}  [{mode_tag}{sess_tag}]"
    )
    cv2.putText(frame, hud_text, (10, 28),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 180), 1, cv2.LINE_AA)


# ---------------------------------------------------------------------------
# Entity → dict helper
# ---------------------------------------------------------------------------

def entity_to_dict(entity: TrackedEntity, seat: DeskSeat | None, meta: dict | None = None) -> dict:
    """Serialise a TrackedEntity to a plain JSON-safe dict for the REST / WS API."""
    state = _entity_visual_state(entity, seat)
    role = meta.get("role", "student") if meta else "student"
    dept = meta.get("department", "") if meta else ""
    pos = meta.get("position", "") if meta else ""

    # Distinctive highlight for staff/faculty
    color_hex = "#06b6d4" if (role == "staff" and state == "confirmed") else _HEX_COLOURS[state]

    return {
        "track_id": entity.track_id,
        "person_name": entity.person_name,
        "role": role,
        "department": dept,
        "position": pos,
        "is_confirmed": entity.is_confirmed,
        "recognition_confidence": round(float(entity.recognition_confidence), 3),
        "bbox": [round(float(v), 1) for v in entity.bbox.tolist()],
        "seat_id": entity.seat_id,
        "state": state,
        "color_hex": color_hex,
    }


# ---------------------------------------------------------------------------
# Threaded Webcam Grabber (Non-blocking, Hardware 30+ FPS on Windows)
# ---------------------------------------------------------------------------

class ThreadedWebcam:
    """
    High-performance non-blocking webcam grabber.
    Continuously polls camera in a dedicated background thread with MJPG hardware
    decode to eliminate USB bandwidth throttling and guarantee 30+ FPS on Windows.
    """
    def __init__(self, device_id: int = 0, width: int = 640, height: int = 480, target_fps: float = 30.0):
        self.device_id = device_id
        # Try DirectShow on Windows for fast hardware negotiation
        self.cap = cv2.VideoCapture(device_id, cv2.CAP_DSHOW)
        if not self.cap.isOpened():
            self.cap = cv2.VideoCapture(device_id)

        if not self.cap.isOpened():
            raise RuntimeError(f"Could not open webcam index {device_id}")

        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        if width and height:
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cap.set(cv2.CAP_PROP_FPS, target_fps)
        try:
            self.cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)
        except Exception:
            pass
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        self._frame: Optional[np.ndarray] = None
        self._ret: bool = False
        self._timestamp: datetime = datetime.now()
        self._frame_count: int = 0
        self._stopped = threading.Event()
        self._lock = threading.Lock()

        # Capture first frame
        ret, frame = self.cap.read()
        if ret and frame is not None:
            self._frame = frame
            self._ret = True

        self._thread = threading.Thread(target=self._capture_loop, daemon=True, name="WebcamGrabber")
        self._thread.start()

    def _capture_loop(self):
        fail_count = 0
        while not self._stopped.is_set():
            ret, frame = self.cap.read()
            if ret and frame is not None:
                fail_count = 0
                with self._lock:
                    self._frame = frame
                    self._ret = True
                    self._timestamp = datetime.now()
                    self._frame_count += 1
            else:
                fail_count += 1
                if fail_count > 15:
                    logger.warning("Webcam read failed %d times on device %s, reconnecting...", fail_count, self.device_id)
                    try:
                        self.cap.release()
                    except Exception:
                        pass
                    time.sleep(0.15)
                    self.cap = cv2.VideoCapture(self.device_id, cv2.CAP_DSHOW)
                    if not self.cap.isOpened():
                        self.cap = cv2.VideoCapture(self.device_id)
                    self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
                    self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                    fail_count = 0
                time.sleep(0.005)

    def read(self) -> Tuple[bool, Optional[np.ndarray], datetime, int]:
        with self._lock:
            if self._frame is not None:
                return self._ret, self._frame.copy(), self._timestamp, self._frame_count
        return False, None, datetime.now(), self._frame_count

    def release(self):
        self._stopped.set()
        if self._thread.is_alive():
            self._thread.join(timeout=0.5)
        if self.cap and self.cap.isOpened():
            self.cap.release()


# ---------------------------------------------------------------------------
# PipelineRunner
# ---------------------------------------------------------------------------

class PipelineRunner:
    """
    Wraps the full CV/AI pipeline in a background thread.
    The main loop grabs frames, runs YOLO + InsightFace, tracks entities,
    renders the annotated display frame, and pushes it to the WebSocket
    manager via a thread-safe queue.
    """

    def __init__(
        self,
        config: dict,
        shared_state: dict,
        ws_manager: "WSManager",
        frame_queue: queue.Queue,
    ) -> None:
        self._config = config
        self._state = shared_state
        self._ws_manager = ws_manager
        self._frame_queue = frame_queue   # (frame_jpg: bytes, entities_json: str)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

        # Session tracking
        self._session_start_ts: float | None = None

        # Dynamic video source management
        self._source = None
        self._source_lock = threading.Lock()
        source_cfg = config.get("source", {})
        self._current_source_info = {
            "type": source_cfg.get("type", "webcam"),
            "device_id": source_cfg.get("webcam_device_id", 0),
            "stream_url": source_cfg.get("file_path", "") or source_cfg.get("rtsp_url", ""),
        }

    # ── Lifecycle ────────────────────────────────────────────────────────

    def start(self) -> None:
        """Start the pipeline in a background daemon thread."""
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="PipelineThread",
            daemon=True,
        )
        self._thread.start()
        logger.info("Pipeline thread started.")

    def stop(self) -> None:
        """Signal the pipeline thread to stop and wait for it."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=10)
        logger.info("Pipeline thread stopped.")

    # ── Control setters (called from API routers) ────────────────────────

    def set_overlay_mode(self, mode: str) -> None:
        """Change overlay rendering mode: 'brackets' | 'box' | 'silhouette'."""
        self._state["overlay_mode"] = mode

    def set_app_mode(self, mode: str) -> None:
        """Switch application mode: 'college' | 'office'."""
        self._state["app_mode"] = mode

    def set_debug_mode(self, enabled: bool) -> None:
        """Toggle debug overlay mode."""
        self._state["debug_mode"] = enabled

    def set_similarity_threshold(self, threshold: float) -> None:
        """Dynamically update face matching threshold in live AI pipeline."""
        self._state["similarity_threshold"] = threshold
        if hasattr(self, "_matcher") and self._matcher:
            self._matcher.similarity_threshold = threshold
            logger.info("Live similarity threshold set to %.3f", threshold)

    def set_grace_period(self, seconds: float) -> None:
        """Dynamically update grace period countdown in live seat grid."""
        self._state["grace_period_seconds"] = seconds
        if hasattr(self, "_seat_grid") and self._seat_grid:
            self._seat_grid.grace_period_sec = seconds
            logger.info("Live grace period set to %.1f s", seconds)

    def get_source_info(self) -> dict:
        """Return the current video source configuration."""
        with self._source_lock:
            return dict(self._current_source_info)

    def switch_source(self, src_type: str = "webcam", device_id: int = 0, stream_url: str = "") -> bool:
        """Dynamically switch video input source (e.g. from Laptop webcam to Phone Link or IP stream)."""
        logger.info("Switching video source to %s (id=%s, url=%s)", src_type, device_id, stream_url)
        with self._source_lock:
            old_source = self._source
            new_source = None
            try:
                if src_type in ["file", "stream", "rtsp"] and stream_url:
                    new_source = FileSource(stream_url)
                else:
                    new_source = ThreadedWebcam(
                        device_id=int(device_id),
                        width=640,
                        height=480,
                        target_fps=30.0,
                    )
                self._source = new_source
                self._current_source_info = {
                    "type": src_type,
                    "device_id": int(device_id),
                    "stream_url": stream_url,
                }
                if old_source:
                    try:
                        old_source.release()
                    except Exception:
                        pass
                logger.info("Video source switched successfully.")
                return True
            except Exception as e:
                logger.error("Failed to switch video source: %s", e)
                if new_source:
                    try:
                        new_source.release()
                    except Exception:
                        pass
                return False

    def start_session(self) -> None:
        """Mark a formal attendance session as started."""
        self._state["session_active"] = True
        self._session_start_ts = time.time()
        logger.info("Attendance session started.")

    def end_session(self) -> dict:
        """
        End the current attendance session and return a summary dict
        containing all recorded attendees and their durations.
        """
        self._state["session_active"] = False
        ended_at = time.time()
        started_at = self._session_start_ts or ended_at
        duration = ended_at - started_at

        # Build summary from last known entities + sessions JSON
        attendees = list(self._state.get("entities", []))

        summary = {
            "session_id": datetime.fromtimestamp(started_at).strftime("%Y%m%d_%H%M%S"),
            "started_at": datetime.fromtimestamp(started_at).isoformat(),
            "ended_at": datetime.fromtimestamp(ended_at).isoformat(),
            "duration_minutes": round(duration / 60, 2),
            "attendees": attendees,
        }

        self._session_start_ts = None
        logger.info("Attendance session ended. Duration: %.1f min", duration / 60)
        return summary

    # ── Main pipeline loop ───────────────────────────────────────────────

    def _run(self) -> None:  # noqa: C901
        """
        Core pipeline loop — mirrors run_pipeline.py but feeds the WebSocket
        manager instead of rendering to an X11/Win32 window.

        Keeps running until stop() is called or an unrecoverable error occurs.
        On transient errors (e.g. camera disconnect) it sleeps briefly and retries.
        """
        cfg = self._config
        source_cfg = cfg.get("source", {})
        det_cfg    = cfg.get("detection", {})
        qg_cfg     = cfg.get("quality_gate", {})
        track_cfg  = cfg.get("tracking", {})
        seat_cfg   = cfg.get("seat_grid", {})
        rec_cfg    = cfg.get("recognition", {})

        while not self._stop_event.is_set():
            source = None
            try:
                # ── Initialise models ────────────────────────────────────
                logger.info("Initialising pipeline models …")

                # YOLO person detector (ONNX GPU with CUDAExecutionProvider)
                model_name = det_cfg.get("yolo_model", "yolov8s.onnx")
                if not model_name.endswith(".onnx"):
                    model_name = "yolov8s.onnx"
                yolo = YoloDetector(
                    model_path=str(ROOT / model_name),
                    conf_thresh=float(det_cfg.get("yolo_conf_thresh", 0.4)),
                )

                # InsightFace engine (SCRFD + ArcFace)
                quality_gate = FaceQualityGate(
                    min_width_px=int(qg_cfg.get("min_face_width_px", 45)),
                    min_laplacian_var=float(qg_cfg.get("min_laplacian_variance", 15.0)),
                    max_yaw_deg=float(qg_cfg.get("max_yaw_degrees", 42.0)),
                    max_pitch_deg=float(qg_cfg.get("max_pitch_degrees", 35.0)),
                    max_edge_clip_ratio=float(qg_cfg.get("max_edge_clip_ratio", 0.15)),
                    camera_tilt_deg=float(qg_cfg.get("camera_downward_tilt_deg", 25.0)),
                )
                engine = FaceEngine(
                    models_root=str(ROOT / "data"),
                    det_size=(480, 480),
                    quality_gate=quality_gate,
                )

                store = get_store()
                matcher = FaceMatcher(
                    store=store,
                    similarity_threshold=rec_cfg.get("similarity_threshold", 0.45),
                    margin_threshold=rec_cfg.get("margin_threshold", 0.08),
                )

                tracker = UnifiedTracker(
                    max_age=track_cfg.get("max_age", 45),
                    min_hits=track_cfg.get("min_hits", 2),
                    iou_threshold=track_cfg.get("iou_threshold", 0.25),
                    suppress_iou_thresh=track_cfg.get("iou_merge_threshold", 0.35),
                )

                seat_grid = DynamicSeatGrid(
                    dwell_time_sec=seat_cfg.get("anchor_dwell_seconds", 8.0),
                    grace_period_sec=seat_cfg.get("grace_period_seconds", 120.0),
                    seat_overlap_thresh=seat_cfg.get("seat_overlap_thresh", 0.25),
                    velocity_threshold=seat_cfg.get("velocity_threshold", 4.0),
                )

                session_manager = AttendanceSessionManager(
                    json_log_path=str(ROOT / "data" / "attendance_sessions.json"),
                    break_threshold_sec=20.0,
                )

                # Expose live objects for dynamic REST updates & in-browser enrollment
                self._engine = engine
                self._matcher = matcher
                self._seat_grid = seat_grid
                self._session_manager = session_manager

                # ── Open video source ────────────────────────────────────
                with self._source_lock:
                    if self._source is None:
                        src_type = source_cfg.get("type", "webcam")
                        if src_type == "file" and source_cfg.get("file_path"):
                            self._source = FileSource(source_cfg["file_path"])
                        else:
                            self._source = ThreadedWebcam(
                                device_id=int(source_cfg.get("webcam_device_id", 0)),
                                width=640,
                                height=480,
                                target_fps=30.0,
                            )

                frame_times: list[float] = []
                frame_idx = 0
                avg_fps = 30.0
                last_wall_time = 0.0
                last_person_boxes: list[np.ndarray] = []
                last_faces: list = []
                last_matches: list = []
                yolo_interval = 8
                target_frame_dt = 1.0 / 30.0
                entities: list = []

                last_fidx = -1

                logger.info("Pipeline running at 30 FPS target")

                while not self._stop_event.is_set():
                    t0 = time.perf_counter()
                    with self._source_lock:
                        cur_source = self._source
                    if cur_source is None:
                        time.sleep(0.01)
                        continue
                    ret, frame, _ts, fidx = cur_source.read()
                    if not ret or frame is None:
                        time.sleep(0.004)
                        continue

                    h, w = frame.shape[:2]
                    current_time = time.time()
                    overlay_mode = self._state.get("overlay_mode", "brackets")

                    # If this is a fresh camera frame, update AI detections
                    if fidx != last_fidx:
                        last_fidx = fidx
                        frame_idx += 1

                        # ── Step A: YOLO person detection (every 8 camera frames) ──
                        need_yolo = (len(tracker.trackers) == 0) or (frame_idx % yolo_interval == 0) or (len(last_person_boxes) == 0)
                        if need_yolo:
                            last_person_boxes = yolo.detect_persons(frame)
                        person_boxes = [b.copy() for b in last_person_boxes]

                        # ── Step B: Face Detection & Recognition (every 2 camera frames) ──
                        need_faces = (frame_idx % 2 == 0) or (len(last_faces) == 0 and frame_idx < 6)

                        if need_faces:
                            raw_faces = engine.process_frame(frame)
                            faces = [f for f in raw_faces if f.embedding is not None]
                            matches = [matcher.match(f.embedding) for f in faces]
                            last_faces = faces
                            last_matches = matches
                        else:
                            faces = None
                            matches = None

                        # Synthesise upper-body box from face if YOLO missed
                        active_faces = faces if faces is not None else last_faces
                        for f in active_faces:
                            fx1, fy1, fx2, fy2 = f.bbox
                            fw = fx2 - fx1
                            fh = fy2 - fy1
                            contained = any(
                                fx1 >= pb[0] - 10 and fy1 >= pb[1] - 10 and
                                fx2 <= pb[2] + 10 and fy2 <= pb[3] + 10
                                for pb in person_boxes
                            )
                            if not contained:
                                person_boxes.append(np.array([
                                    max(0, fx1 - fw * 0.4),
                                    max(0, fy1 - fh * 0.2),
                                    min(w, fx2 + fw * 0.4),
                                    min(h, fy2 + fh * 1.8),
                                ], dtype=np.float32))

                        # ── Step C: Kalman tracking + face-body fusion ───────
                        entities = tracker.update(person_boxes, faces, matches, current_time)

                        # Enrich entities with role & faculty status before seat grid anchoring
                        for e in entities:
                            if e.person_name and store:
                                meta = store.get_metadata(e.person_name)
                                if meta:
                                    e.role = meta.get("role", "student")
                                    e.is_faculty = (e.role == "staff")

                        # ── Step D: Seat grid anchoring ──────────────────────
                        entities = seat_grid.update(entities, current_time=current_time)

                        # ── Step E: Session logging ──────────────────────────
                        for e in entities:
                            if e.is_confirmed and e.person_name:
                                session_manager.record_presence(
                                    person_name=e.person_name,
                                    confidence=e.recognition_confidence,
                                    current_time=current_time,
                                    dt_sec=1.0 / max(10.0, avg_fps),
                                )
                        session_manager.tick(current_time=current_time)
                    else:
                        # Smooth Kalman prediction on intermediate 30 FPS stream frames
                        for trk in tracker.trackers:
                            trk.predict()

                    # ── Step F: Render display frame ─────────────────────
                    seat_map = {s.assigned_track_id: s for s in seat_grid.get_active_seats()}
                    burn_overlays = self._state.get("burn_overlays", False)

                    if burn_overlays:
                        display = frame.copy()
                        for e in entities:
                            draw_entity_on_frame(display, e, seat_map.get(e.track_id), overlay_mode)
                        present_names = {e.person_name for e in entities if e.person_name and e.is_confirmed}
                        for s in seat_grid.get_away_grace_seats(present_names=present_names):
                            gx1, gy1, gx2, gy2 = [int(v) for v in s.anchor_box]
                            draw_entity_brackets(display, gx1, gy1, gx2, gy2, _COLOURS["grace"], thickness=1)
                    else:
                        display = frame

                    # FPS measurement (real wall-clock interval)
                    t_now = time.perf_counter()
                    if last_wall_time > 0:
                        dt_wall = t_now - last_wall_time
                        frame_times.append(dt_wall)
                        if len(frame_times) > 30:
                            frame_times.pop(0)
                        avg_fps = len(frame_times) / sum(frame_times) if frame_times else 30.0
                    last_wall_time = t_now

                    confirmed_cnt  = sum(1 for e in entities if e.is_confirmed)
                    active_desks   = len(seat_grid.get_active_seats())
                    total_in_room  = len(entities)

                    if burn_overlays:
                        draw_hud(
                            display,
                            fps=avg_fps,
                            present=confirmed_cnt,
                            desks=active_desks,
                            total=total_in_room,
                            app_mode=self._state.get("app_mode", "college"),
                            session_active=self._state.get("session_active", False),
                        )

                    # ── Fast JPEG Encode ─────────────────────────────────
                    ok, jpeg_buf = cv2.imencode(
                        ".jpg", display,
                        [cv2.IMWRITE_JPEG_QUALITY, 70],
                    )
                    if not ok:
                        continue
                    frame_jpg = jpeg_buf.tobytes()

                    # ── Serialise entity metadata ────────────────────────
                    store = getattr(self._matcher, "store", None) if hasattr(self, "_matcher") and self._matcher else None
                    entity_dicts = [
                        entity_to_dict(
                            e,
                            seat_map.get(e.track_id),
                            store.get_metadata(e.person_name) if (store and e.person_name) else None,
                        )
                        for e in entities
                    ]
                    faculty_entity = next((e for e in entity_dicts if e.get("role") == "staff" and e.get("is_confirmed")), None)
                    stats_dict = {
                        "fps": round(avg_fps, 1),
                        "present_count": confirmed_cnt,
                        "total_in_room": total_in_room,
                        "active_desks": active_desks,
                        "session_active": self._state.get("session_active", False),
                        "app_mode": self._state.get("app_mode", "college"),
                        "overlay_mode": overlay_mode,
                        "debug_mode": self._state.get("debug_mode", False),
                        "faculty_present": faculty_entity is not None,
                        "faculty_name": faculty_entity.get("person_name") if faculty_entity else None,
                        "faculty_dept": faculty_entity.get("department") if faculty_entity else None,
                        "faculty_pos": faculty_entity.get("position") if faculty_entity else None,
                    }
                    payload_json = json.dumps({
                        "entities": entity_dicts,
                        "stats": stats_dict,
                        "timestamp": datetime.utcnow().isoformat() + "Z",
                    })

                    # ── Update shared state (read by REST endpoints) ─────
                    self._state["entities"] = entity_dicts
                    self._state["stats"]    = stats_dict
                    self._state["last_frame_jpg"] = frame_jpg

                    # ── Push to WebSocket queue (drop oldest if full) ────
                    try:
                        self._frame_queue.put_nowait((frame_jpg, payload_json))
                    except queue.Full:
                        try:
                            _ = self._frame_queue.get_nowait()
                            self._frame_queue.put_nowait((frame_jpg, payload_json))
                        except Exception:
                            pass

                    # ── Pace to 30.0 FPS cadence ─────────────────────────
                    elapsed = time.perf_counter() - t0
                    sleep_dur = target_frame_dt - elapsed
                    if sleep_dur > 0.001:
                        time.sleep(sleep_dur)

            except Exception as exc:
                logger.exception("Pipeline error (will retry in 3 s): %s", exc)
                time.sleep(3)
            finally:
                with self._source_lock:
                    if self._source is not None:
                        try:
                            self._source.release()
                        except Exception:
                            pass
                        self._source = None
                session_manager_local = locals().get("session_manager")
                if session_manager_local:
                    try:
                        session_manager_local.save_sessions()
                    except Exception:
                        pass
