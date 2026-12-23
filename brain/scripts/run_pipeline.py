"""
Phase 2 — Live Recognition Pipeline & Visualizer with Classroom Ceiling-Corner Optimization.
Processes frames from webcam or recorded video file in real time:
  - Fuses YOLO Person/Upper-Body Detection with InsightFace GPU SCRFD.
  - Multi-Object Kalman Filter tracking: eliminates bounding box vanishing and jitter.
  - Spatial IoU Suppression: guarantees ZERO duplicate bounding boxes for one person.
  - Dynamic Seat/Desk Anchoring: maintains attendance when looking down at laptops/notebooks for long durations.
  - Temporary Away Grace Period: preserves identity when stepping away for up to 2 minutes.
  - Continuous Session State Machine: logs first-in, last-seen, and active duration.
  - Real-time HUD overlay: FPS, Present, Active Desks, Total People.

Usage:
  python brain/scripts/run_pipeline.py                     # Runs on webcam
  python brain/scripts/run_pipeline.py --source file.mp4   # Runs on recorded video
  python brain/scripts/run_pipeline.py --headless          # Runs without GUI window
"""

import sys
import time
import argparse
import warnings
from pathlib import Path
import cv2
import yaml
import numpy as np
from rich.console import Console

warnings.filterwarnings("ignore")

# Add project root to path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import brain.core.cuda_init
from brain.sources.video_source import WebcamSource, FileSource, VideoSource
from brain.core.detector import FaceEngine
from brain.core.quality import FaceQualityGate
from brain.core.matcher import FaceMatcher, MatchOutcome, get_store
from brain.core.tracker import UnifiedTracker, TrackedEntity
from brain.core.seat_grid import DynamicSeatGrid, DeskSeat, SeatState
from brain.core.session_manager import AttendanceSessionManager
from ultralytics import YOLO

console = Console()


def load_config(config_path: str = "configs/config.yaml") -> dict:
    p = Path(config_path)
    if p.exists():
        with open(p, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    return {}


# ---------------------------------------------------------------------------
# Overlay mode registry — shared between pipeline loop and FastAPI backend.
# "brackets" (default): 4 corner L-shapes, minimal visual noise.
# "box": full rectangle (legacy / debug mode).
# "silhouette": reserved for YOLO-seg phase; falls back to brackets for now.
# NOTE: draw_entity._overlay_mode is set AFTER draw_entity is defined below.
# ---------------------------------------------------------------------------
_OVERLAY_MODE_STATE = {"mode": "brackets"}  # dict is mutable; avoids forward-ref issue


def set_overlay_mode(mode: str) -> None:
    """
    Set the global overlay render mode.
    Called by the FastAPI /api/settings/overlay endpoint or CLI args.
    Thread-safe: attribute write is atomic in CPython.

    Args:
        mode: One of "brackets", "box", or "silhouette".
    """
    if mode not in ("brackets", "box", "silhouette"):
        raise ValueError(f"Unknown overlay mode: {mode!r}. Use 'brackets', 'box', or 'silhouette'.")
    _OVERLAY_MODE_STATE["mode"] = mode
    console.print(f"[cyan]Overlay mode → {mode}[/cyan]")


def _draw_corner_brackets(
    frame: np.ndarray,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    color: tuple,
    thickness: int = 2,
    length: int = 22,
) -> None:
    """
    Draws 4 corner L-shape bracket markers instead of a full rectangle.
    Gives a cleaner, less obtrusive overlay — the person is clearly marked
    without covering the entire background area inside the box.

    Args:
        frame:     OpenCV BGR image to draw on (in-place).
        x1, y1:   Top-left corner of the bounding box.
        x2, y2:   Bottom-right corner of the bounding box.
        color:     BGR color tuple.
        thickness: Line thickness (pixels).
        length:    Length of each corner arm (pixels).
    """
    ln = min(length, (x2 - x1) // 3, (y2 - y1) // 3)  # clamp for tiny boxes
    # Top-left
    cv2.line(frame, (x1, y1), (x1 + ln, y1), color, thickness, cv2.LINE_AA)
    cv2.line(frame, (x1, y1), (x1, y1 + ln), color, thickness, cv2.LINE_AA)
    # Top-right
    cv2.line(frame, (x2, y1), (x2 - ln, y1), color, thickness, cv2.LINE_AA)
    cv2.line(frame, (x2, y1), (x2, y1 + ln), color, thickness, cv2.LINE_AA)
    # Bottom-left
    cv2.line(frame, (x1, y2), (x1 + ln, y2), color, thickness, cv2.LINE_AA)
    cv2.line(frame, (x1, y2), (x1, y2 - ln), color, thickness, cv2.LINE_AA)
    # Bottom-right
    cv2.line(frame, (x2, y2), (x2 - ln, y2), color, thickness, cv2.LINE_AA)
    cv2.line(frame, (x2, y2), (x2, y2 - ln), color, thickness, cv2.LINE_AA)


def draw_entity(display: np.ndarray, entity: TrackedEntity, seat: DeskSeat = None) -> None:
    """
    Renders exactly ONE clean overlay per person with state-based badges.
    Overlay style is controlled by draw_entity._overlay_mode:
      - "brackets" (default): 4 corner L-shapes — minimal visual noise.
      - "box": full rectangle — legacy/debug mode.
      - "silhouette": reserved for YOLO-seg; falls back to brackets.
    State colors:
      - Green:  Confirmed & Face Active
      - Cyan:   Seated at Desk (Note-taking / Looking down at laptop)
      - Yellow: Uncertain Face Match
      - Red:    Unknown Person
    """
    x1, y1, x2, y2 = entity.bbox.astype(int)
    h_frame, w_frame = display.shape[:2]

    # Constrain to frame boundaries
    x1 = max(0, min(w_frame - 1, x1))
    y1 = max(0, min(h_frame - 1, y1))
    x2 = max(0, min(w_frame - 1, x2))
    y2 = max(0, min(h_frame - 1, y2))

    if x2 <= x1 or y2 <= y1:
        return

    # Determine visual state and color
    if entity.is_confirmed and entity.person_name:
        if entity.is_note_taking or (seat and seat.state == SeatState.NOTE_TAKING):
            # Cyan / Sky Blue: Desk Active, Looking Down / Writing
            color = (230, 190, 0)
            seat_tag = f"[Seat #{entity.seat_id}] " if entity.seat_id else ""
            label = f"{seat_tag}{entity.person_name} (Desk Active)"
        else:
            # Bright Emerald Green: Confirmed & Face Looking Up
            color = (0, 225, 0)
            seat_tag = f"[Seat #{entity.seat_id}] " if entity.seat_id else ""
            conf_pct = int(entity.recognition_confidence * 100)
            label = f"{seat_tag}{entity.person_name} ({conf_pct}%)"

    elif entity.person_name and not entity.is_confirmed:
        # Yellow / Gold: Candidate Match
        color = (0, 215, 255)
        label = f"? {entity.person_name} ({int(entity.recognition_confidence*100)}%)"

    else:
        # Coral Red: Unknown visitor / student
        color = (0, 0, 240)
        label = "Unknown Person"

    # ----------------------------------------------------------------
    # Overlay mode: read from module-level dict (set by set_overlay_mode())
    # Modes: "box" (full rectangle), "brackets" (corner L-shapes, default)
    # ----------------------------------------------------------------
    _mode = _OVERLAY_MODE_STATE.get("mode", "brackets")
    thickness = 2

    if _mode == "box":
        # Legacy full rectangle
        cv2.rectangle(display, (x1, y1), (x2, y2), color, thickness)
    else:
        # Corner bracket L-shapes — clean, professional, minimal visual noise
        _draw_corner_brackets(display, x1, y1, x2, y2, color, thickness, length=22)

    # Label background badge
    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = 0.52
    (text_w, text_h), baseline = cv2.getTextSize(label, font, font_scale, 1)

    bar_h = 44
    # If the top of the box is close to or under the HUD banner, draw badge INSIDE the box
    if y1 < bar_h + text_h + 10:
        badge_y1 = max(bar_h + 2, y1)
        badge_y2 = badge_y1 + text_h + 8
        text_y = badge_y1 + text_h + 3
    else:
        badge_y1 = max(0, y1 - text_h - 10)
        badge_y2 = y1
        text_y = y1 - 6

    badge_x2 = min(w_frame, x1 + text_w + 12)

    cv2.rectangle(display, (x1, badge_y1), (badge_x2, badge_y2), color, -1)
    text_color = (0, 0, 0) if (color == (0, 225, 0) or color == (0, 215, 255) or color == (230, 190, 0)) else (255, 255, 255)
    cv2.putText(display, label, (x1 + 6, text_y), font, font_scale, text_color, 1, cv2.LINE_AA)

    # Draw 5 facial landmarks if currently visible
    if entity.face_landmarks is not None:
        for pt in entity.face_landmarks:
            px, py = int(pt[0]), int(pt[1])
            if 0 <= px < w_frame and 0 <= py < h_frame:
                cv2.circle(display, (px, py), 2, (255, 255, 255), -1)


def draw_grace_seat(display: np.ndarray, seat: DeskSeat) -> None:
    """
    Renders a dashed amber box for a student temporarily away on grace countdown.
    """
    x1, y1, x2, y2 = seat.anchor_box.astype(int)
    h_frame, w_frame = display.shape[:2]
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(w_frame, x2), min(h_frame, y2)

    rem = int(seat.grace_remaining_sec)
    mins, secs = divmod(rem, 60)
    label = f"[Seat #{seat.seat_id}] {seat.assigned_person} (Away Grace {mins}:{secs:02d})"
    color = (0, 165, 255)  # Amber

    # Draw dotted / dashed rectangle
    cv2.rectangle(display, (x1, y1), (x2, y2), color, 1, cv2.LINE_AA)

    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = 0.50
    (text_w, text_h), _ = cv2.getTextSize(label, font, font_scale, 1)
    badge_y1 = max(0, y1 - text_h - 8)
    cv2.rectangle(display, (x1, badge_y1), (min(w_frame, x1 + text_w + 10), y1), color, -1)
    cv2.putText(display, label, (x1 + 5, y1 - 5), font, font_scale, (0, 0, 0), 1, cv2.LINE_AA)


def draw_hud_banner(
    display: np.ndarray,
    fps: float,
    present_cnt: int,
    active_desks: int,
    total_in_room: int,
    mode_name: str = "Classroom Corner",
):
    h, w = display.shape[:2]
    bar_h = 44

    # Dark translucent dashboard bar
    overlay = display.copy()
    cv2.rectangle(overlay, (0, 0), (w, bar_h), (16, 18, 24), -1)
    cv2.addWeighted(overlay, 0.88, display, 0.12, 0, display)

    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = 0.50
    thickness = 1

    col_w = w // 5
    fps_color = (0, 255, 0) if fps >= 18 else (0, 200, 255)

    cv2.putText(display, f"FPS: {fps:.1f}", (14, 28), font, font_scale, fps_color, 2, cv2.LINE_AA)
    cv2.putText(display, f"Present: {present_cnt}", (col_w * 1 + 5, 28), font, font_scale, (0, 230, 0), thickness, cv2.LINE_AA)
    cv2.putText(display, f"Desks: {active_desks}", (col_w * 2 + 5, 28), font, font_scale, (230, 190, 0), thickness, cv2.LINE_AA)
    cv2.putText(display, f"In Room: {total_in_room}", (col_w * 3 + 5, 28), font, font_scale, (255, 255, 255), thickness, cv2.LINE_AA)
    cv2.putText(display, f"{mode_name}", (col_w * 4 + 5, 28), font, font_scale, (200, 200, 200), 1, cv2.LINE_AA)


def run_pipeline(
    source_type: str = "webcam",
    source_path: str = "",
    headless: bool = False,
    save_output: str = "",
):
    cfg = load_config()

    # 1. Quality Gate with Ceiling-Corner Camera Angle Compensation
    q_cfg = cfg.get("quality_gate", {})
    quality_gate = FaceQualityGate(
        min_width_px=q_cfg.get("min_face_width_px", 45),
        min_laplacian_var=q_cfg.get("min_laplacian_variance", 15.0),
        max_yaw_deg=q_cfg.get("max_yaw_degrees", 42.0),
        max_pitch_deg=q_cfg.get("max_pitch_degrees", 35.0),
        max_edge_clip_ratio=q_cfg.get("max_edge_clip_ratio", 0.15),
        camera_tilt_deg=q_cfg.get("camera_downward_tilt_deg", 25.0),
    )

    # 2. Face Engine on GPU
    console.print("\n[bold cyan]Initializing Face Engine on NVIDIA GPU (SCRFD + ArcFace)...[/bold cyan]")
    engine = FaceEngine(models_root="data", quality_gate=quality_gate)

    # 3. YOLO Upper-Body / Person Detector
    yolo_model_path = cfg.get("detection", {}).get("yolo_model", "yolov8s.pt")
    console.print(f"[bold cyan]Loading YOLO Person Detector ({yolo_model_path})...[/bold cyan]")
    yolo_detector = YOLO(yolo_model_path)

    # 4. Storage & Matcher
    store = get_store()
    is_postgres = hasattr(store, "log_event")
    console.print(f"[dim]  Storage backend: {'PostgreSQL + pgvector' if is_postgres else 'JSON file store'}[/dim]")
    r_cfg = cfg.get("recognition", {})
    matcher = FaceMatcher(
        store=store,
        similarity_threshold=r_cfg.get("similarity_threshold", 0.45),
        margin_threshold=r_cfg.get("margin_threshold", 0.08),
    )

    enrolled = store.list_people()
    console.print(f"[green]✓ Enrolled profiles loaded: {len(enrolled)} person(s)[/green]")
    for name, cnt in enrolled.items():
        console.print(f"  • {name} ({cnt} biometric vectors)")

    # 5. Unified Kalman Tracker
    t_cfg = cfg.get("tracking", {})
    tracker = UnifiedTracker(
        max_age=t_cfg.get("max_age", 45),
        min_hits=t_cfg.get("min_hits", 2),
        iou_threshold=t_cfg.get("iou_threshold", 0.25),
        suppress_iou_thresh=t_cfg.get("iou_merge_threshold", 0.35),
    )

    # 6. Dynamic Seat Grid & Bench Anchoring
    s_cfg = cfg.get("seat_grid", {})
    seat_grid = DynamicSeatGrid(
        dwell_time_sec=s_cfg.get("anchor_dwell_seconds", 8.0),
        grace_period_sec=s_cfg.get("grace_period_seconds", 120.0),
        seat_overlap_thresh=s_cfg.get("seat_overlap_thresh", 0.40),
        velocity_threshold=s_cfg.get("velocity_threshold", 3.5),
    )

    # 7. Attendance Session State Machine
    session_manager = AttendanceSessionManager(
        json_log_path="data/attendance_sessions.json",
        break_threshold_sec=20.0,
        db_store=store if is_postgres else None,
    )

    # 8. Setup Video Source
    if source_type == "file" or source_path:
        console.print(f"\n[cyan]Opening recorded video file: {source_path}[/cyan]")
        source = FileSource(file_path=source_path, real_time=True)
    else:
        dev_id = cfg.get("source", {}).get("webcam_device_id", 0)
        console.print(f"\n[cyan]Opening webcam device {dev_id}...[/cyan]")
        source = WebcamSource(device_id=dev_id)

    w, h = source.resolution
    console.print(f"[green]✓ Source resolution: {w}x{h} @ {source.fps:.1f} FPS[/green]")

    writer = None
    if save_output:
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(save_output, fourcc, source.fps, (w, h))
        console.print(f"[green]✓ Saving output video to: {save_output}[/green]")

    if not headless:
        win_title = "AI Attendance - Phase 2 Classroom & Office Live View"
        cv2.namedWindow(win_title, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(win_title, max(960, w), max(540, h))

    console.print("\n[bold green]Phase 2 Pipeline running! Press 'Q' or ESC in video window to stop.[/bold green]\n")

    frame_times = []
    total_processed = 0
    yolo_interval = 2          # Run YOLO person detector every 2nd frame for maximum FPS
    last_person_boxes = []

    try:
        for frame, ts, frame_idx in source:
            t0 = time.perf_counter()
            current_time = time.time()

            # Step A: Person / Upper-body detection
            # Run YOLO periodically (every 8 frames) or immediately if no active tracks exist
            need_yolo = (len(tracker.trackers) == 0) or (frame_idx % 8 == 0) or (len(last_person_boxes) == 0)
            if need_yolo:
                yolo_res = yolo_detector(frame, classes=[0], verbose=False, conf=0.35)
                raw_boxes = []
                for box in yolo_res[0].boxes:
                    coords = box.xyxy[0].cpu().numpy()
                    raw_boxes.append(coords)
                last_person_boxes = raw_boxes
            person_boxes = [b.copy() for b in last_person_boxes]

            # Step B: GPU Face Detection & Recognition
            faces = engine.process_frame(frame)
            matches = [matcher.match(f.embedding) for f in faces]

            # Synthesize upper-body box from face if YOLO momentarily missed person
            for f in faces:
                fx1, fy1, fx2, fy2 = f.bbox
                fw = fx2 - fx1
                fh = fy2 - fy1
                # Check if this face is already enclosed in any person box
                contained = False
                for pb in person_boxes:
                    if fx1 >= pb[0] - 10 and fy1 >= pb[1] - 10 and fx2 <= pb[2] + 10 and fy2 <= pb[3] + 10:
                        contained = True
                        break
                if not contained:
                    # Construct upper-body box around face
                    synth_box = np.array([
                        max(0, fx1 - fw * 0.4),
                        max(0, fy1 - fh * 0.2),
                        min(w, fx2 + fw * 0.4),
                        min(h, fy2 + fh * 1.8),
                    ], dtype=np.float32)
                    person_boxes.append(synth_box)

            # Step C: Multi-Object Kalman Tracking & Face-Body Fusion
            entities = tracker.update(person_boxes, faces, matches, current_time=current_time)

            # Step D: Dynamic Seat Grid & Bench Anchoring
            entities = seat_grid.update(entities, current_time=current_time)

            # Step E: Attendance Session Logging
            for e in entities:
                if e.is_confirmed and e.person_name:
                    session_manager.record_presence(
                        person_name=e.person_name,
                        confidence=e.recognition_confidence,
                        current_time=current_time,
                        dt_sec=1.0 / max(5.0, source.fps),
                    )

            session_manager.tick(current_time=current_time)

            # Step F: Render Visuals
            display = frame.copy()
            seat_map = {s.assigned_track_id: s for s in seat_grid.get_active_seats()}

            # 1. Render active entities (1 box per person, zero duplicates!)
            for e in entities:
                s = seat_map.get(e.track_id)
                draw_entity(display, e, s)

            # 2. Render grace period seats ONLY for students who are NOT currently in the frame
            present_names = {e.person_name for e in entities if e.person_name and e.is_confirmed}
            for s in seat_grid.get_away_grace_seats(present_names=present_names):
                draw_grace_seat(display, s)

            # 3. Calculate FPS & draw HUD
            dt = time.perf_counter() - t0
            frame_times.append(dt)
            if len(frame_times) > 30:
                frame_times.pop(0)
            avg_fps = len(frame_times) / sum(frame_times)

            confirmed_cnt = sum(1 for e in entities if e.is_confirmed)
            active_seats_cnt = len(seat_grid.get_active_seats())
            total_in_room = len(entities)

            draw_hud_banner(
                display,
                fps=avg_fps,
                present_cnt=confirmed_cnt,
                active_desks=active_seats_cnt,
                total_in_room=total_in_room,
                mode_name=f"Classroom [{_OVERLAY_MODE_STATE.get('mode', 'brackets')}]",
            )

            if writer:
                writer.write(display)

            if not headless:
                cv2.imshow(win_title, display)
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q') or key == 27:
                    break
                elif key == ord('o'):
                    # Cycle overlay mode: brackets → box → brackets
                    _current = _OVERLAY_MODE_STATE.get("mode", "brackets")
                    _next = "box" if _current == "brackets" else "brackets"
                    set_overlay_mode(_next)
                    console.print(f"[yellow]⌨  Overlay toggled → {_next} (press O again to switch)[/yellow]")

            total_processed += 1
            if headless and total_processed % 30 == 0:
                console.print(f"  Frame {total_processed} | FPS: {avg_fps:.1f} | Present: {confirmed_cnt} | Desks: {active_seats_cnt}")

    finally:
        source.release()
        if writer:
            writer.release()
        if not headless:
            cv2.destroyAllWindows()
        session_manager.save_sessions()

    console.print(f"\n[bold green]Pipeline finished. Total frames processed: {total_processed}[/bold green]\n")
    console.print(f"[cyan]Attendance Summary: {session_manager.get_summary_text()}[/cyan]")


def main():
    parser = argparse.ArgumentParser(description="Phase 2 Live Recognition Pipeline with Ceiling-Corner Optimization")
    parser.add_argument("--source", type=str, default="", help="Path to video file (omit to use live webcam)")
    parser.add_argument("--headless", action="store_true", help="Run without graphical window")
    parser.add_argument("--output", type=str, default="", help="Path to save processed video file")
    parser.add_argument(
        "--overlay",
        type=str,
        default="brackets",
        choices=["brackets", "box", "silhouette"],
        help="Overlay render style: 'brackets' (default, corner L-shapes), 'box' (full rectangle), 'silhouette' (future seg mask)",
    )
    args = parser.parse_args()

    # Apply overlay mode from CLI argument before pipeline starts
    set_overlay_mode(args.overlay)

    run_pipeline(
        source_type="file" if args.source else "webcam",
        source_path=args.source,
        headless=args.headless,
        save_output=args.output,
    )


if __name__ == "__main__":
    main()
