<div align="center">

<img src="docs/assets/hero-motion-poster.svg" alt="AttendIQ — Motion Poster" width="100%" />

<br />

[![License: MIT](https://img.shields.io/badge/License-MIT-10b981?style=for-the-badge)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-00b4d8?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.162.0-10b981?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 19](https://img.shields.io/badge/React-19.3-38bdf8?style=flat-square&logo=react&logoColor=white)](https://react.dev/)
[![Stream](https://img.shields.io/badge/Live_Stream-28.4_FPS-f59e0b?style=flat-square)](#key-metrics--visual-data)
[![Endpoints](https://img.shields.io/badge/API_Routes-25-7dd3fc?style=flat-square)](#usage--api-reference)

**Edge-native, privacy-first classroom biometric attendance and 3D spatial tracking studio — running 100% locally on an NVIDIA RTX GPU with zero cloud dependencies.**

[Quick Start](#-quick-start) · [Architecture](#-architecture--pipeline) · [Visual Data](#-key-metrics--visual-data) · [API Reference](#-usage--api-reference)

</div>

---

## Overview

**AttendIQ** replaces manual roll calls and cloud biometric subscriptions with a local computer-vision command studio. It runs **YOLOv8s (ONNX CUDA)**, **InsightFace SCRFD + ArcFace 512-D**, **Kalman upper-body fusion tracking**, and a **local Qwen 2.5 LLM (via Ollama)** directly on laptop hardware at a continuous 30 FPS target — keeping all face embeddings and session logs strictly on disk.

### Key Highlights

- **Role-Aware Classroom Anchoring** — Faculty/staff are anchored exclusively to the elevated **Front Dais & Blackboard**, never lumped into the student `4×4` desk matrix.
- **In-Browser 5-Angle Biometric Enrollment** — Click `+ Quick Enroll` anywhere in the dashboard to capture 5 facial poses (`frontal`, `left`, `right`, `tilt up`, `tilt down`) and hot-reload ArcFace vectors straight into RAM with zero restarts.
- **Hot-Swappable Camera Sources** — Switch live between **Laptop Webcam (`Camera 0`)**, **Windows Phone Link / USB (`Camera 1`)**, and **Wi-Fi IP / RTSP streams** without dropping WebSocket clients.
- **Single-Command Startup** — `.\start_server.ps1` orchestrates PostgreSQL + `pgvector` (Docker, with automatic JSON fallback), Ollama AI, incremental frontend builds, port cleanup, backend launch, and browser open.
- **Three Whole-App Themes** — Instant CSS-variable theme toggle across every route and 3D scene: **Vibrant Academic** *(default)*, **Studio Obsidian**, and **Modern Daylight**.
- **Privacy-First Local AI Assistant** — Natural-language attendance Q&A and session summaries streamed over SSE from a local **Qwen 2.5** model via Ollama.

---

## Architecture & Pipeline

<p align="center">
  <img src="docs/assets/architecture.svg" alt="AttendIQ Architecture and Pipeline" width="100%" />
</p>

1. **Capture** — Non-blocking `ThreadedWebcam` (DirectShow + MJPG with auto-reconnect watchdog) supports laptop webcam, Phone Link, or RTSP/HTTP streams.
2. **Detect** — `YoloDetector` runs `yolov8s.onnx` on ONNX Runtime `CUDAExecutionProvider` (every 8 frames) paired with InsightFace `buffalo_l` (`SCRFD` + `ArcFace`) and a pitch-compensated quality gate.
3. **Track & Match** — `UnifiedTracker` fuses upper-body and face detections via Kalman filters with spatial IoU suppression (zero duplicate boxes) and matches 512-D ArcFace embeddings using cosine similarity + margin checks.
4. **Spatial Classroom Twin** — `DynamicSeatGrid` anchors stationary students to desks after an 8 s dwell timer with a 120 s away-grace countdown while routing faculty profiles to the front dais.
5. **Studio UI & Local AI** — FastAPI streams paired JSON metadata + JPEG frames over `/ws/stream` to a full-scale React 19 canvas and Three.js (`R3F`) 3D map, while serving REST APIs and Ollama Qwen 2.5 SSE chat.

---

## Key Metrics & Visual Data

<p align="center">
  <img src="docs/assets/pipeline-metrics.svg" alt="AttendIQ Inference Benchmarks and Thresholds" width="100%" />
</p>

| Metric | Value | Notes |
| :--- | :---: | :--- |
| **Live WebSocket Stream** | `28.4 FPS` | Measured end-to-end on RTX 5050 Laptop GPU (30 FPS target) |
| **FaceEngine Latency** | `12.0 ms` | InsightFace SCRFD + ArcFace on ONNX Runtime CUDA |
| **YOLOv8s Latency** | `18.0 ms` | Person detection (`yolov8s.onnx`, runs every 8th camera frame) |
| **Embedding Dimensionality** | `512-D` | Multi-angle ArcFace manifold (cosine similarity ≥ `0.45`, margin ≥ `0.08`) |
| **Desk Anchor / Grace** | `8 s / 120 s` | Configurable via `configs/config.yaml` and `/api/settings` |
| **REST + WS + SSE Surface** | `25 routes` | Across 7 FastAPI routers + WebSocket stream + health & SPA fallback |

<p align="center">
  <img src="docs/assets/codebase-overview.svg" alt="AttendIQ Codebase and Bundle Composition" width="100%" />
</p>

---

## Project Structure

```text
AttendIQ/
├── backend/
│   ├── main.py                  # FastAPI entrypoint, WS bridge, SPA fallback, CORS
│   ├── models.py                # Pydantic schemas (entities, enroll, settings, seats)
│   ├── pipeline_runner.py       # Threaded 30 FPS vision pipeline + camera hot-swap
│   ├── ws_manager.py            # WebSocket fan-out broadcaster
│   ├── requirements_backend.txt # Pinned backend dependencies
│   └── routers/                 # attendance, cameras, chat, seats, session, settings, students
├── brain/
│   ├── core/                    # detector, yolo_detector, quality, matcher, tracker, seat_grid
│   ├── db/                      # SQLAlchemy + pgvector models, connection & repository
│   ├── scripts/                 # enroll.py CLI, run_pipeline.py, init_database.py, checks
│   ├── sources/                 # Video source abstractions
│   └── requirements.txt         # Pinned CV, GPU & DB dependencies
├── configs/
│   └── config.yaml              # Detection, quality gate, tracking & seat grid parameters
├── docker/
│   └── docker-compose.yml       # PostgreSQL 16 + pgvector (:5432) & pgAdmin (:5050)
├── frontend/
│   ├── src/
│   │   ├── components/          # Layout, CameraSwitcher, ThemeSwitcher, EnrollDrawer
│   │   ├── hooks/               # useWebSocket (ImageBitmap decode loop)
│   │   ├── lib/                 # Typed REST API client
│   │   ├── pages/               # LiveFeed, Seats (3D), Attendance, Students, Reports, Chat, Settings
│   │   └── store/               # Zustand global state & theme persistence
│   └── README.md
├── docs/assets/
│   ├── hero-motion-poster.svg   # Animated SVG hero poster
│   ├── architecture.svg         # Animated 5-stage system pipeline diagram
│   ├── pipeline-metrics.svg     # RTX 5050 latency bars & config gates
│   └── codebase-overview.svg    # Source LOC & Vite bundle breakdown
├── start_server.ps1             # Single-command full-stack launcher
├── start_server.bat             # Double-click wrapper for start_server.ps1
├── .env.example                 # Environment variable template (copy to .env)
├── .gitignore                   # Excludes models, venv, node_modules, and PII data
├── DESIGN.md                    # Industrial command-studio design system tokens
├── PRODUCT.md                   # Product scope, principles & benchmarks
├── LICENSE                      # MIT © 2026 Karthikeyan051
└── README.md
```

---

## Quick Start

### 1. Clone & Set Up Environment

```powershell
git clone https://github.com/Karthikeyan051/AttendIQ.git
cd AttendIQ

# Copy environment template
copy .env.example .env

# Create Python 3.12 virtual environment and install pinned dependencies
python -m venv .venv
.\.venv\Scripts\pip.exe install -r brain\requirements.txt -r backend\requirements_backend.txt

# Install frontend dependencies & build dist/
cd frontend
pnpm install   # or: npm install
npm run build
cd ..
```

### 2. Model Weights (Not Committed to Git)

Model binaries exceed GitHub's 100 MB limit and are excluded via `.gitignore`:

- **InsightFace `buffalo_l`** (`w600k_r50.onnx`, `1k3d68.onnx`, `det_10g.onnx`, `2d106det.onnx`, `genderage.onnx`) — auto-downloaded to `data/models/buffalo_l/` on first run.
- **YOLOv8s** (`yolov8s.onnx` / `yolov8s.pt`) — place in repo root (export via `ultralytics` if missing: `yolo export model=yolov8s.pt format=onnx`).
- **Ollama (Optional AI Chat)** — install [Ollama](https://ollama.com/) and run `ollama pull qwen2.5:3b` (or `qwen2.5:0.5b`).

### 3. Launch Everything With One Command

```powershell
.\start_server.ps1
```

*(Or double-click `start_server.bat`.)* The launcher checks/starts PostgreSQL (`pgvector` via Docker, falling back cleanly to local JSON), starts Ollama if installed, rebuilds `frontend/dist/` only when sources changed, clears stale port `8000` listeners, starts FastAPI + GPU pipeline, and opens **`http://localhost:8000/live`**.

| Flag | Purpose |
| :--- | :--- |
| `-Rebuild` | Force a fresh `npm run build` |
| `-SkipDocker` | Skip starting PostgreSQL / pgAdmin containers |
| `-SkipOllama` | Skip auto-starting the Ollama daemon |
| `-NoBrowser` | Do not auto-open the browser tab |

### Environment Variables

| Variable | Default | Purpose |
| :--- | :---: | :--- |
| `POSTGRES_DB` | `ai_attendance` | PostgreSQL database name |
| `POSTGRES_USER` | `postgres` | PostgreSQL username |
| `POSTGRES_PASSWORD` | `change_me_local_password` | PostgreSQL password (used by Docker & backend) |
| `POSTGRES_HOST` | `localhost` | Database host |
| `POSTGRES_PORT` | `5432` | Database port |
| `DATABASE_URL` | *(unset)* | Optional full SQLAlchemy connection URI override |
| `PGADMIN_DEFAULT_EMAIL` | `admin@attendance.local` | Optional pgAdmin login email |
| `PGADMIN_DEFAULT_PASSWORD` | `change_me_pgadmin_password` | Optional pgAdmin login password |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local Ollama server endpoint |
| `CORS_ORIGINS` | `localhost:8000,5173` | Comma-separated allowed browser origins |
| `VITE_API_URL` | `http://localhost:8000` | Backend base URL for frontend requests |

---

## Usage & API Reference

Interactive Swagger docs are served at **`http://localhost:8000/docs`**.

| Group | Method & Path | Description |
| :--- | :--- | :--- |
| **Stream** | `WS /ws/stream` | Paired JSON metadata + raw JPEG frames at 30 FPS target |
| **Health** | `GET /api/health` | Service status & version check |
| **Session** | `GET /api/session/current`, `POST /start`, `POST /end`, `GET /history` | Manage live attendance sessions |
| **Students & Staff** | `GET /api/students`, `GET /{name}`, `POST /enroll`, `DELETE /{name}` | Roster CRUD & 5-angle in-browser enrollment |
| **Attendance** | `GET /api/attendance`, `GET /export/csv`, `GET /export/json` | Query & export session records |
| **Seats** | `GET /api/seats`, `GET /layout`, `POST /layout` | Live seat assignments & saved layout |
| **Cameras** | `GET /api/cameras`, `POST /switch` | List options & hot-swap webcam / Phone Link / RTSP |
| **Settings** | `GET /api/settings`, `POST /`, `POST /overlay`, `POST /mode` | Runtime thresholds, overlay & college/office mode |
| **Qwen AI** | `POST /api/chat`, `POST /api/chat/summary` | Local Ollama SSE streaming Q&A & session recap |

### CLI Face Enrollment (Optional)

```powershell
# Guided 5-angle webcam enrollment (Student or Staff)
.\.venv\Scripts\python.exe brain\scripts\enroll.py --name "Dr. Raman" --webcam --role "Staff" --dept "Computer Science"

# List or remove profiles
.\.venv\Scripts\python.exe brain\scripts\enroll.py --list
.\.venv\Scripts\python.exe brain\scripts\enroll.py --delete "Dr. Raman"
```

---

## Tech Stack

- **Vision & AI:** ONNX Runtime GPU (`1.19.2`), InsightFace (`2.1`, SCRFD + ArcFace 512-D), Ultralytics YOLOv8 (`8.4.202`, AGPL-3.0), OpenCV (`4.11.0.86`), BoxMOT (`26.0.0`), Ollama (Qwen 2.5)
- **Backend:** Python 3.12, FastAPI (`0.162.0`), Uvicorn (`0.54.0`), WebSockets (`17.4`), HTTPX (`0.28.1`), Pydantic (`2.14.3`)
- **Database:** PostgreSQL 16 + `pgvector` (Docker Compose) via SQLAlchemy (`2.1.8`) with automatic local JSON fallback
- **Frontend:** React 19, TypeScript, Vite 8, Tailwind CSS, Three.js / React Three Fiber, Recharts, Framer Motion, Zustand, TanStack Query

---

## Notes & Limitations

- **Licensing Notice:** Ultralytics YOLO is licensed under **AGPL-3.0**; keep usage internal/academic or replace the detector weights/runtime if distributing commercially.
- **Biometric Privacy:** `.gitignore` intentionally excludes `data/enrollments/`, `data/attendance_sessions.json`, `data/test_frame.jpg`, and all `*.onnx` / `*.pt` model files so no personal faces, embeddings, or oversized binaries are ever pushed.
- **Hardware Targeting:** Frame-rate benchmarks (`28.4 FPS`) were measured on an NVIDIA RTX 5050 Laptop GPU on Windows 11 with DirectShow MJPG capture. CPU-only systems will run at lower frame rates.
- **Localhost Defaults:** Default PostgreSQL credentials in `docker-compose.yml` are for local development only — override them in `.env` before exposing any port beyond localhost.

---

## License

Released under the [MIT License](LICENSE) © 2026 Karthikeyan051.
