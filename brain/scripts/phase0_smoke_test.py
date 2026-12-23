"""
Phase 0 — Hardware & Environment Smoke Test
============================================
Run this after installing requirements.txt to verify:
1. ONNX Runtime detects the RTX 5050 GPU
2. InsightFace loads the buffalo_l model pack on GPU
3. YOLO loads and runs on GPU
4. Webcam opens and returns frames
5. FPS benchmark: how fast one full-pipeline frame takes

Usage:
    python brain/scripts/phase0_smoke_test.py
    python brain/scripts/phase0_smoke_test.py --no-webcam   # skip webcam if headless
"""

import sys
import os
import time
import argparse
from pathlib import Path

# Add project root to path first
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# Initialize CUDA environment (DLL directory registration + preloading)
try:
    import brain.core.cuda_init
    _cuda_ok = True
except Exception as e:
    _cuda_ok = False

from rich.console import Console
from rich.table import Table
from rich.panel import Panel

console = Console()


def check_python():
    v = sys.version_info
    ok = v.major == 3 and v.minor >= 11
    return f"{v.major}.{v.minor}.{v.micro}", ok


def check_numpy():
    try:
        import numpy as np
        return np.__version__, True
    except ImportError:
        return "NOT INSTALLED", False


def check_opencv():
    try:
        import cv2
        return cv2.__version__, True
    except ImportError:
        return "NOT INSTALLED", False


def check_onnxruntime():
    try:
        import onnxruntime as ort
        providers = ort.get_available_providers()
        cuda_ok = "CUDAExecutionProvider" in providers
        return ort.__version__, providers, cuda_ok
    except ImportError:
        return "NOT INSTALLED", [], False


def check_insightface():
    try:
        import insightface
        return insightface.__version__, True
    except ImportError:
        return "NOT INSTALLED", False


def check_ultralytics():
    try:
        import ultralytics
        return ultralytics.__version__, True
    except ImportError:
        return "NOT INSTALLED", False


def check_boxmot():
    try:
        import boxmot
        return getattr(boxmot, "__version__", "installed"), True
    except ImportError:
        return "NOT INSTALLED", False


def check_webcam():
    try:
        import cv2
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            return False, "No webcam found at device 0"
        ret, frame = cap.read()
        cap.release()
        if ret and frame is not None:
            h, w = frame.shape[:2]
            return True, f"Frame captured: {w}x{h}"
        return False, "Webcam opened but no frame returned"
    except Exception as e:
        return False, str(e)


def load_insightface_model():
    try:
        import insightface
        import numpy as np

        console.print("  Loading InsightFace buffalo_l model pack...", style="dim")
        app = insightface.app.FaceAnalysis(
            name="buffalo_l",
            providers=["CUDAExecutionProvider", "CPUExecutionProvider"]
        )
        app.prepare(ctx_id=0, det_size=(640, 640))

        dummy = np.zeros((640, 640, 3), dtype=np.uint8)
        t0 = time.perf_counter()
        faces = app.get(dummy)
        t1 = time.perf_counter()
        elapsed_ms = (t1 - t0) * 1000

        return True, f"Loaded OK | Dummy inference: {elapsed_ms:.1f} ms | Faces on blank: {len(faces)}"
    except Exception as e:
        return False, str(e)


def load_yolo_model():
    try:
        from ultralytics import YOLO
        import numpy as np

        console.print("  Loading YOLOv8s model...", style="dim")
        model = YOLO("yolov8s.pt")

        dummy = np.zeros((640, 640, 3), dtype=np.uint8)
        t0 = time.perf_counter()
        results = model(dummy, classes=[0], verbose=False)
        t1 = time.perf_counter()
        elapsed_ms = (t1 - t0) * 1000

        try:
            device = str(next(model.model.parameters()).device)
        except Exception:
            device = "unknown"
        return True, f"Loaded OK | Dummy inference: {elapsed_ms:.1f} ms | Device: {device}"
    except Exception as e:
        return False, str(e)


def fps_benchmark(n_frames: int = 30):
    try:
        import cv2
        import insightface

        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            return False, "Cannot open webcam for benchmark"

        app = insightface.app.FaceAnalysis(
            name="buffalo_l",
            providers=["CUDAExecutionProvider", "CPUExecutionProvider"]
        )
        app.prepare(ctx_id=0, det_size=(640, 640))

        console.print(f"  Running FPS benchmark ({n_frames} frames)...", style="dim")
        times = []
        for _ in range(n_frames):
            ret, frame = cap.read()
            if not ret:
                break
            t0 = time.perf_counter()
            _ = app.get(frame)
            t1 = time.perf_counter()
            times.append(t1 - t0)

        cap.release()

        if not times:
            return False, "No frames captured"

        avg_ms = (sum(times) / len(times)) * 1000
        fps = 1000 / avg_ms
        min_ms = min(times) * 1000
        max_ms = max(times) * 1000

        result = (
            f"Avg: {avg_ms:.1f} ms/frame ({fps:.1f} FPS) | "
            f"Min: {min_ms:.1f} ms | Max: {max_ms:.1f} ms"
        )
        return fps >= 5.0, result
    except Exception as e:
        return False, str(e)


def print_summary(results: dict):
    table = Table(title="Phase 0 — Smoke Test Results", show_header=True, header_style="bold cyan")
    table.add_column("Check", style="bold", width=30)
    table.add_column("Result", width=60)
    table.add_column("Status", width=10, justify="center")

    for name, (ok, detail) in results.items():
        status = "[green]✅ PASS[/green]" if ok else "[red]❌ FAIL[/red]"
        table.add_row(name, str(detail), status)

    console.print()
    console.print(table)

    all_pass = all(ok for ok, _ in results.values())
    if all_pass:
        console.print(Panel(
            "[bold green]All checks passed! Ready to move to Phase 1.[/bold green]\n"
            "GPU is working. InsightFace and YOLO are loaded. Pipeline is functional.",
            border_style="green"
        ))
    else:
        console.print(Panel(
            "[bold red]Some checks failed. Fix the issues above before Phase 1.[/bold red]",
            border_style="red"
        ))

    return all_pass


def main():
    parser = argparse.ArgumentParser(description="Phase 0 Hardware Smoke Test")
    parser.add_argument("--no-webcam", action="store_true", help="Skip webcam checks")
    parser.add_argument("--skip-models", action="store_true", help="Skip model loading (fast dependency check only)")
    parser.add_argument("--benchmark-frames", type=int, default=30, help="Frames for FPS benchmark")
    args = parser.parse_args()

    console.print(Panel(
        "[bold cyan]AI Attendance System — Phase 0 Smoke Test[/bold cyan]\n"
        "RTX 5050 Laptop GPU | Python 3.12 | CUDA 12.x libs",
        border_style="cyan"
    ))

    if _cuda_ok:
        console.print("[dim]  CUDA environment initialized successfully (NVIDIA DLLs loaded)[/dim]")
    else:
        console.print("[yellow]  Warning: CUDA environment initialization returned False[/yellow]")

    results = {}

    console.print("\n[bold]1. Checking Python...[/bold]")
    ver, ok = check_python()
    results["Python version"] = (ok, f"{ver} {'(3.11+ required)' if not ok else '✓'}")

    console.print("[bold]2. Checking packages...[/bold]")
    ver, ok = check_numpy()
    results["numpy"] = (ok, ver)

    ver, ok = check_opencv()
    results["opencv-python"] = (ok, ver)

    ver, providers, cuda_ok = check_onnxruntime()
    results["onnxruntime-gpu"] = (ver != "NOT INSTALLED", ver)
    results["ONNX CUDA EP"] = (cuda_ok, f"{'✓ GPU active' if cuda_ok else '❌ GPU not found'} | providers: {providers}")

    ver, ok = check_insightface()
    results["insightface"] = (ok, ver)

    ver, ok = check_ultralytics()
    results["ultralytics (YOLO)"] = (ok, ver)

    ver, ok = check_boxmot()
    results["boxmot (ByteTrack)"] = (ok, ver)

    if not args.no_webcam:
        console.print("[bold]3. Checking webcam...[/bold]")
        ok, detail = check_webcam()
        results["Webcam (device 0)"] = (ok, detail)

    if not args.skip_models:
        console.print("[bold]4. Loading InsightFace buffalo_l...[/bold]")
        ok, detail = load_insightface_model()
        results["InsightFace buffalo_l (GPU)"] = (ok, detail)

        console.print("[bold]5. Loading YOLOv8s...[/bold]")
        ok, detail = load_yolo_model()
        results["YOLOv8s person detector"] = (ok, detail)

        if not args.no_webcam:
            console.print("[bold]6. FPS benchmark (InsightFace on webcam)...[/bold]")
            ok, detail = fps_benchmark(args.benchmark_frames)
            results[f"FPS benchmark (target >=5)"] = (ok, detail)

    print_summary(results)


if __name__ == "__main__":
    main()
