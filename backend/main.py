"""
AI Attendance System — FastAPI Backend
======================================
Serves the React frontend and provides:
  - WebSocket /ws/stream  : annotated JPEG frames + JSON entity metadata
  - REST /api/*           : session, students, attendance, chat, seats, settings
  - Static /              : built React frontend (frontend/dist)

Startup sequence:
  1. Load config.yaml
  2. Create PipelineRunner (wraps the CV2/AI pipeline in a background thread)
  3. Start async frame-drain loop (pulls from queue → WebSocket broadcast)
  4. Start uvicorn server

Press Ctrl+C to stop.  Sessions are saved on shutdown.
"""

import asyncio
import json
import logging
import os
import queue
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from backend.ws_manager import WSManager
from backend.pipeline_runner import PipelineRunner
from backend.routers import session, students, attendance, chat, seats, settings as settings_router, cameras

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(name)s  %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Global singletons shared across the whole app
# ---------------------------------------------------------------------------

ws_manager = WSManager()

# Thread-safe queue: pipeline thread puts (frame_jpg, entities_json) tuples here;
# the async drain loop reads and broadcasts them over WebSocket.
frame_queue: queue.Queue = queue.Queue(maxsize=4)  # max 4 buffered frames

# Shared state dict — written by pipeline thread, read by REST routers
shared_state: dict = {
    "entities": [],
    "stats": {
        "fps": 0.0,
        "present_count": 0,
        "total_in_room": 0,
        "active_desks": 0,
        "session_active": False,
        "app_mode": "college",
        "overlay_mode": "brackets",
        "debug_mode": False,
    },
    "session_active": False,
    "overlay_mode": "brackets",
    "app_mode": "college",
    "debug_mode": False,
    "last_frame_jpg": None,
}

pipeline: PipelineRunner | None = None


# ---------------------------------------------------------------------------
# Lifespan — startup / shutdown
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    global pipeline

    # Load config
    config_path = Path(__file__).resolve().parents[1] / "configs" / "config.yaml"
    try:
        import yaml
        with open(config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)
    except Exception:
        config = {}

    # Start pipeline in background thread
    pipeline = PipelineRunner(
        config=config,
        shared_state=shared_state,
        ws_manager=ws_manager,
        frame_queue=frame_queue,
    )
    pipeline.start()
    # Expose to routers immediately after creation
    app.state.shared_state = shared_state
    app.state.pipeline = pipeline
    logger.info("Pipeline started.")

    # Start async frame-drain task (thread → WebSocket bridge)
    drain_task = asyncio.create_task(_frame_drain_loop())

    yield  # --- server is running ---

    # Shutdown
    drain_task.cancel()
    if pipeline:
        pipeline.stop()
    logger.info("Pipeline stopped.")


async def _frame_drain_loop() -> None:
    """
    Drain frames from the pipeline's thread-safe queue and broadcast
    them to all connected WebSocket clients.
    Runs entirely in the async event loop — never blocks.
    """
    while True:
        try:
            if not frame_queue.empty():
                frame_jpg, entities_json = frame_queue.get_nowait()
                await ws_manager.broadcast_frame(frame_jpg, entities_json)
            else:
                await asyncio.sleep(0.002)  # fast poll — guarantees 30+ FPS dispatch
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.warning("Frame drain error: %s", exc)
            await asyncio.sleep(0.1)


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(
    title="AI Attendance System",
    description="Real-time face recognition attendance backend",
    version="2.0.0",
    lifespan=lifespan,
)

# CORS — configurable via CORS_ORIGINS env var (comma-separated)
_cors_env = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:8000,http://127.0.0.1:8000,http://localhost:5173,http://127.0.0.1:5173",
)
_cors_origins = [o.strip() for o in _cors_env.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials="*" not in _cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

# NOTE: shared_state and pipeline are set in the lifespan context manager above.
# Routers access them via request.app.state.shared_state and request.app.state.pipeline.


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------

@app.websocket("/ws/stream")
async def websocket_stream(ws: WebSocket):
    """
    Main streaming endpoint.
    Protocol per tick:
      1. Text  → JSON {"entities":[...], "stats":{...}, "timestamp":"..."}
      2. Binary → raw JPEG bytes
    Browser should connect once and handle both message types.
    """
    await ws_manager.connect(ws)
    try:
        while True:
            # Keep the connection alive; actual data is pushed by _frame_drain_loop
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        pass
    finally:
        await ws_manager.disconnect(ws)


# ---------------------------------------------------------------------------
# Include routers
# ---------------------------------------------------------------------------

app.include_router(session.router,    prefix="/api/session",    tags=["session"])
app.include_router(students.router,   prefix="/api/students",   tags=["students"])
app.include_router(attendance.router, prefix="/api/attendance", tags=["attendance"])
app.include_router(chat.router,       prefix="/api/chat",       tags=["chat"])
app.include_router(seats.router,      prefix="/api/seats",      tags=["seats"])
app.include_router(settings_router.router, prefix="/api/settings", tags=["settings"])
app.include_router(cameras.router,    prefix="/api/cameras",    tags=["cameras"])


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

@app.get("/api/health")
async def health():
    """Quick health check — always returns 200 if the server is up."""
    return {"status": "ok", "version": "2.0.0"}


# ---------------------------------------------------------------------------
# Serve React SPA frontend (built) with client-side routing fallback
# ---------------------------------------------------------------------------

_frontend_dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
_assets_dir = _frontend_dist / "assets"
if _assets_dir.exists():
    app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="assets")

@app.get("/{full_path:path}", include_in_schema=False)
async def serve_spa(full_path: str):
    """Serve static files or fall back to index.html for client-side React routes (/live, /seats, etc.)."""
    if full_path:
        target = _frontend_dist / full_path
        if target.is_file():
            return FileResponse(target)
    index_file = _frontend_dist / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"detail": "Frontend dist not found. Run 'cd frontend && npm run build'."}


# ---------------------------------------------------------------------------
# Dev entrypoint
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=False, log_level="info")

