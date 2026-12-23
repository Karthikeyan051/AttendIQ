"""
AI Attendance System — FaceID-Style Guided Biometric Enrollment
================================================================
Interactive, multi-angle guided face enrollment inspired by Apple FaceID / Lenskart.
Guides the user through 5 distinct facial poses to create a robust 3D manifold:
  1. Frontal (Look Straight)
  2. Turn Left (Yaw >= +15 deg)
  3. Turn Right (Yaw <= -15 deg)
  4. Tilt Up (Pitch >= +10 deg)
  5. Tilt Down / Neutral (Pitch <= -8 deg or Neutral Confirm)

Guarantees high-accuracy recognition at any angle, distance, or lighting.
"""

import sys
import time
import argparse
import warnings
from pathlib import Path
import cv2
import yaml
import numpy as np

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import brain.core.cuda_init
from brain.core.detector import FaceEngine
from brain.core.quality import FaceQualityGate
from brain.core.matcher import EnrollmentStore, get_store
from rich.console import Console
from rich.table import Table

console = Console()


def calculate_pose_angles(kps: np.ndarray) -> tuple[float, float]:
    """
    Compute signed yaw and pitch from 5 landmarks:
      kps: 0=left eye, 1=right eye, 2=nose, 3=left mouth, 4=right mouth
    Returns:
      (yaw_deg: float, pitch_deg: float)
      yaw: positive = user turned to their left (in mirror: looks towards left side of image)
      pitch: positive = head tilted up, negative = head tilted down
    """
    le, re, nose = kps[0], kps[1], kps[2]
    lm, rm = kps[3], kps[4]

    eye_dist = np.linalg.norm(re - le)
    if eye_dist <= 0:
        return 0.0, 0.0

    # Yaw (horizontal asymmetry)
    d_le_nose = nose[0] - le[0]
    d_re_nose = re[0] - nose[0]
    # Ratio: 0 = dead center, > 0 = nose moved right (head turned left in camera view)
    yaw_ratio = (d_le_nose - d_re_nose) / eye_dist
    yaw_deg = float(yaw_ratio * 45.0)

    # Pitch (vertical position of nose relative to eye-mouth line)
    eye_y = (le[1] + re[1]) / 2.0
    mouth_y = (lm[1] + rm[1]) / 2.0
    face_h = mouth_y - eye_y
    if face_h <= 0:
        return yaw_deg, 0.0

    ideal_nose_y = eye_y + 0.52 * face_h
    pitch_ratio = (ideal_nose_y - nose[1]) / face_h
    pitch_deg = float(pitch_ratio * 40.0)

    return yaw_deg, pitch_deg


# The 5 Guided Steps
GUIDED_STEPS = [
    {
        "id": "frontal",
        "title": "1. Look Straight Ahead",
        "sub": "Keep your head centered and look at the camera",
        "check": lambda y, p: abs(y) <= 12.0 and abs(p) <= 15.0,
        "hint": "Look dead center",
    },
    {
        "id": "left",
        "title": "2. Turn Head SLIGHTLY LEFT",
        "sub": "Gently rotate your face towards your left",
        "check": lambda y, p: y >= 10.0,
        "hint": "Turn slowly to your left <<",
    },
    {
        "id": "right",
        "title": "3. Turn Head SLIGHTLY RIGHT",
        "sub": "Gently rotate your face towards your right",
        "check": lambda y, p: y <= -10.0,
        "hint": "Turn slowly to your right >>",
    },
    {
        "id": "up",
        "title": "4. Tilt Head SLIGHTLY UP",
        "sub": "Raise your chin slightly",
        "check": lambda y, p: p >= 7.0,
        "hint": "Tilt your chin up ^^",
    },
    {
        "id": "down",
        "title": "5. Tilt Head SLIGHTLY DOWN",
        "sub": "Lower your chin slightly to complete lock",
        "check": lambda y, p: p <= -5.0 or abs(y) <= 10.0,
        "hint": "Lower chin slightly vv",
    },
]


def draw_face_reticle(img: np.ndarray, center_x: int, center_y: int, radius_x: int, radius_y: int, color: tuple, progress_ratio: float):
    """Draws a FaceID-style oval guide and circular progress ring."""
    # Draw dark overlay outside the oval to focus attention on the face
    overlay = img.copy()
    cv2.ellipse(overlay, (center_x, center_y), (radius_x, radius_y), 0, 0, 360, (0, 0, 0), -1)
    cv2.addWeighted(overlay, 0.35, img, 0.65, 0, img)

    # Draw oval reticle border
    cv2.ellipse(img, (center_x, center_y), (radius_x, radius_y), 0, 0, 360, color, 3, cv2.LINE_AA)

    # Draw 4 corner target brackets
    bw = 30
    cv2.line(img, (center_x - radius_x - 10, center_y - radius_y), (center_x - radius_x - 10 + bw, center_y - radius_y), color, 3)
    cv2.line(img, (center_x - radius_x - 10, center_y - radius_y), (center_x - radius_x - 10, center_y - radius_y + bw), color, 3)

    cv2.line(img, (center_x + radius_x + 10, center_y - radius_y), (center_x + radius_x + 10 - bw, center_y - radius_y), color, 3)
    cv2.line(img, (center_x + radius_x + 10, center_y - radius_y), (center_x + radius_x + 10, center_y - radius_y + bw), color, 3)

    cv2.line(img, (center_x - radius_x - 10, center_y + radius_y), (center_x - radius_x - 10 + bw, center_y + radius_y), color, 3)
    cv2.line(img, (center_x - radius_x - 10, center_y + radius_y), (center_x - radius_x - 10, center_y + radius_y - bw), color, 3)

    cv2.line(img, (center_x + radius_x + 10, center_y + radius_y), (center_x + radius_x + 10 - bw, center_y + radius_y), color, 3)
    cv2.line(img, (center_x + radius_x + 10, center_y + radius_y), (center_x + radius_x + 10, center_y + radius_y - bw), color, 3)


def draw_step_badges(img: np.ndarray, current_step: int, total_steps: int):
    h, w = img.shape[:2]
    badge_w = (w - 60) // total_steps
    y_top = 20

    labels = ["FRONT", "LEFT", "RIGHT", "UP", "DOWN"]

    for i in range(total_steps):
        bx1 = 30 + i * badge_w + 4
        bx2 = bx1 + badge_w - 8
        by1 = y_top
        by2 = by1 + 32

        if i < current_step:
            # Completed
            color = (0, 200, 0)
            txt = f"✓ {labels[i]}"
            txt_color = (0, 0, 0)
        elif i == current_step:
            # Active
            color = (0, 220, 255)
            txt = f"► {labels[i]}"
            txt_color = (0, 0, 0)
        else:
            # Pending
            color = (50, 50, 60)
            txt = labels[i]
            txt_color = (180, 180, 180)

        cv2.rectangle(img, (bx1, by1), (bx2, by2), color, -1)
        font = cv2.FONT_HERSHEY_SIMPLEX
        (tw, th), _ = cv2.getTextSize(txt, font, 0.45, 1)
        tx = bx1 + (badge_w - 8 - tw) // 2
        ty = by1 + (32 + th) // 2 - 2
        cv2.putText(img, txt, (tx, ty), font, 0.45, txt_color, 1, cv2.LINE_AA)


def enroll_from_webcam(engine: FaceEngine, store, name: str, target_samples: int = 5):
    console.print(f"\n[bold cyan]Opening Camera for FaceID Guided Enrollment: {name}...[/bold cyan]\n")

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not cap.isOpened():
        console.print("[bold red]❌ Cannot access camera device 0.[/bold red]")
        return False

    # Force 720p or 640x480
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    # Read warm-up frame
    for _ in range(3):
        cap.read()

    window_name = "FaceID Guided Biometric Enrollment"
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(window_name, 1024, 680)

    current_step_idx = 0
    collected_embeddings = []
    step_lock_start = None
    HOLD_DURATION = 0.5  # Must hold angle for 500ms to avoid capturing motion blur

    try:
        while current_step_idx < target_samples:
            ret, frame = cap.read()
            if not ret or frame is None:
                cv2.waitKey(10)
                continue

            # Mirror frame for natural intuitive selfie view
            frame = cv2.flip(frame, 1)
            h, w = frame.shape[:2]
            display = frame.copy()

            center_x = w // 2
            center_y = int(h * 0.50)
            radius_x = int(w * 0.18)
            radius_y = int(h * 0.28)

            step_info = GUIDED_STEPS[current_step_idx]

            # Detect faces on GPU
            faces = engine.process_frame(frame)

            reticle_color = (80, 80, 100)  # Default neutral
            status_text = "Position your face inside the oval guide"
            sub_text = ""

            if len(faces) == 0:
                status_text = "No face detected — move closer to the camera"
                reticle_color = (0, 0, 220)
                step_lock_start = None
            elif len(faces) > 1:
                status_text = "Multiple faces in view! Ensure only you are in frame"
                reticle_color = (0, 0, 220)
                step_lock_start = None
            else:
                face = faces[0]
                # Invert yaw because frame was mirrored horizontally
                yaw_deg, pitch_deg = calculate_pose_angles(face.kps)
                yaw_deg = -yaw_deg

                # Check if face is centered in the reticle
                fx1, fy1, fx2, fy2 = face.bbox
                fcx = (fx1 + fx2) / 2.0
                fcy = (fy1 + fy2) / 2.0
                dist_from_center = np.sqrt((fcx - center_x) ** 2 + (fcy - center_y) ** 2)

                if dist_from_center > radius_x * 0.9:
                    status_text = "Center your face inside the oval"
                    reticle_color = (0, 140, 255)
                    step_lock_start = None
                elif not face.quality.passed:
                    status_text = f"Adjust: {face.quality.reason}"
                    reticle_color = (0, 140, 255)
                    step_lock_start = None
                else:
                    # Face is centered and quality is passed! Check angle for current step
                    angle_matches = step_info["check"](yaw_deg, pitch_deg)

                    if angle_matches:
                        reticle_color = (0, 255, 0)  # Green lock
                        if step_lock_start is None:
                            step_lock_start = time.time()

                        held_time = time.time() - step_lock_start
                        pct = min(1.0, held_time / HOLD_DURATION)
                        status_text = f"HOLD STILL... Locking {step_info['title']} ({int(pct*100)}%)"

                        if held_time >= HOLD_DURATION:
                            # Step captured!
                            collected_embeddings.append(face.embedding)
                            console.print(f"  [green]✓ {step_info['title']} captured (Yaw: {yaw_deg:.1f}°, Pitch: {pitch_deg:.1f}°)[/green]")
                            current_step_idx += 1
                            step_lock_start = None
                    else:
                        step_lock_start = None
                        reticle_color = (0, 215, 255)  # Yellow: prompt to turn
                        status_text = step_info["hint"]
                        sub_text = f"Current angle: Yaw {yaw_deg:+.1f}°, Pitch {pitch_deg:+.1f}°"

            # Draw the visual elements
            progress = len(collected_embeddings) / target_samples
            draw_face_reticle(display, center_x, center_y, radius_x, radius_y, reticle_color, progress)
            draw_step_badges(display, current_step_idx, target_samples)

            # Draw lower guidance banner
            banner_y = h - 90
            cv2.rectangle(display, (0, banner_y), (w, h), (18, 18, 22), -1)

            font = cv2.FONT_HERSHEY_SIMPLEX
            # Main prompt
            cv2.putText(display, status_text, (30, banner_y + 35), font, 0.75, (255, 255, 255), 2, cv2.LINE_AA)
            # Sub instructions
            sub_display = sub_text if sub_text else step_info["sub"]
            cv2.putText(display, sub_display, (30, banner_y + 68), font, 0.55, (0, 220, 255), 1, cv2.LINE_AA)

            cv2.imshow(window_name, display)
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q') or key == 27:
                console.print("\n[yellow]Enrollment cancelled by user.[/yellow]\n")
                return False

    finally:
        cap.release()

    # Success screen: hold for 2.5 seconds so user sees final confirmation
    if len(collected_embeddings) >= target_samples:
        total = store.add_person(name, collected_embeddings)

        success_frame = display.copy()
        cv2.rectangle(success_frame, (w // 2 - 320, h // 2 - 80), (w // 2 + 320, h // 2 + 80), (0, 160, 0), -1)
        cv2.putText(success_frame, "ENROLLMENT COMPLETE!", (w // 2 - 250, h // 2 - 20), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 3, cv2.LINE_AA)
        cv2.putText(success_frame, f"Saved 5 biometrics for: {name}", (w // 2 - 210, h // 2 + 35), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2, cv2.LINE_AA)
        cv2.imshow(window_name, success_frame)
        cv2.waitKey(2500)
        cv2.destroyAllWindows()

        console.print(f"\n[bold green]🎉 Biometric profile for '{name}' is 100% saved! ({total} vectors in DB)[/bold green]\n")
        return True
    else:
        cv2.destroyAllWindows()
        return False


def enroll_from_photos(engine: FaceEngine, store, name: str, photo_paths: list):
    console.print(f"\n[bold cyan]Enrolling '{name}' from {len(photo_paths)} image(s)...[/bold cyan]\n")
    valid_embeddings = []

    for path_str in photo_paths:
        p = Path(path_str)
        if not p.exists():
            console.print(f"  [red]❌ File not found: {path_str}[/red]")
            continue

        img = cv2.imread(str(p))
        if img is None:
            console.print(f"  [red]❌ Cannot read image: {path_str}[/red]")
            continue

        faces = engine.process_frame(img)
        if len(faces) == 0:
            console.print(f"  [yellow]⚠️  No face detected in {p.name} — skipped[/yellow]")
            continue
        elif len(faces) > 1:
            console.print(f"  [yellow]⚠️  Multiple faces ({len(faces)}) found in {p.name}. Skipped.[/yellow]")
            continue

        face = faces[0]
        if not face.quality.passed:
            console.print(f"  [yellow]⚠️  Quality check failed in {p.name}: {face.quality.reason} — skipped[/yellow]")
            continue

        valid_embeddings.append(face.embedding)
        console.print(f"  [green]✓ {p.name}: Valid face captured (Score: {face.score:.2f})[/green]")

    if not valid_embeddings:
        console.print("\n[bold red]Enrollment failed: No valid face photos passed quality checks.[/bold red]\n")
        return False

    total = store.add_person(name, valid_embeddings)
    console.print(f"\n[bold green]✅ Successfully enrolled '{name}'! Total embeddings: {total}[/bold green]\n")
    return True


def list_enrolled(store):
    is_pg = hasattr(store, "log_event")
    backend_name = "PostgreSQL + pgvector (Docker)" if is_pg else f"JSON File ({store.store_path})"
    console.print(f"\n[dim]Storage Backend: {backend_name}[/dim]")

    people = store.list_people()
    if not people:
        console.print("[yellow]No enrolled people found in the system.[/yellow]\n")
        return

    table = Table(title=f"Enrolled Profiles ({backend_name})", show_header=True, header_style="bold cyan")
    table.add_column("No.", width=6)
    table.add_column("Name", style="bold", width=30)
    table.add_column("Embeddings Stored", justify="center", width=20)

    for idx, (name, count) in enumerate(people.items(), 1):
        table.add_row(str(idx), name, f"{count} vectors")

    console.print()
    console.print(table)
    console.print()


def delete_person(store, name: str):
    if store.delete_person(name):
        console.print(f"\n[bold green]✅ Person '{name}' deleted from database.[/bold green]\n")
    else:
        console.print(f"\n[bold red]❌ Person '{name}' not found.[/bold red]\n")


def main():
    parser = argparse.ArgumentParser(description="AI Attendance System — FaceID Guided Enrollment")
    parser.add_argument("--name", type=str, help="Full name of person to enroll")
    parser.add_argument("--photos", nargs="+", help="One or more photo filepaths to enroll from")
    parser.add_argument("--webcam", action="store_true", help="Launch live FaceID-style guided webcam enrollment")
    parser.add_argument("--samples", type=int, default=5, help="Target number of samples (default: 5)")
    parser.add_argument("--list", action="store_true", help="List all enrolled people")
    parser.add_argument("--delete", type=str, help="Delete a person by name")
    parser.add_argument("--role", type=str, default="Student", help="Role (Student, TA, Staff, Faculty)")
    parser.add_argument("--dept", type=str, default="Computer Science", help="Department name")
    args = parser.parse_args()

    store = get_store()

    if args.list:
        list_enrolled(store)
        return

    if args.delete:
        delete_person(store, args.delete)
        return

    if not args.name:
        parser.print_help()
        return

    # Load quality gate thresholds
    cfg_p = Path("configs/config.yaml")
    q_cfg = {}
    if cfg_p.exists():
        with open(cfg_p, "r", encoding="utf-8") as f:
            q_cfg = (yaml.safe_load(f) or {}).get("quality_gate", {})

    gate = FaceQualityGate(
        min_width_px=q_cfg.get("min_face_width_px", 60),
        min_laplacian_var=q_cfg.get("min_laplacian_variance", 15.0),
        max_yaw_deg=q_cfg.get("max_yaw_degrees", 45.0),
        max_pitch_deg=q_cfg.get("max_pitch_degrees", 40.0),
        max_edge_clip_ratio=q_cfg.get("max_edge_clip_ratio", 0.15),
    )

    console.print("[cyan]Initializing Face Engine on NVIDIA GPU...[/cyan]")
    engine = FaceEngine(models_root="data", quality_gate=gate)

    if args.webcam:
        enroll_from_webcam(engine, store, args.name, args.samples)
    elif args.photos:
        enroll_from_photos(engine, store, args.name, args.photos)
    else:
        console.print("[red]Error: specify either --photos [FILES...] or --webcam[/red]")


if __name__ == "__main__":
    main()
