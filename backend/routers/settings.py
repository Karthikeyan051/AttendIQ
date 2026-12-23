"""
Settings router — /api/settings/*

Endpoints:
  GET  /api/settings          → current pipeline settings
  POST /api/settings          → partial update (overlay_mode, app_mode, debug_mode, thresholds)
  POST /api/settings/overlay  → quick overlay mode toggle
  POST /api/settings/mode     → quick app mode toggle
"""

import logging
from typing import Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter()


class SettingsUpdate(BaseModel):
    """Partial settings update — all fields optional."""
    overlay_mode: Optional[str] = None           # "box" | "brackets" | "silhouette"
    app_mode:     Optional[str] = None           # "college" | "office"
    debug_mode:   Optional[bool] = None
    similarity_threshold:   Optional[float] = None
    grace_period_seconds:   Optional[float] = None


class OverlayModeRequest(BaseModel):
    mode: str  # "box" | "brackets" | "silhouette"


class AppModeRequest(BaseModel):
    mode: str  # "college" | "office"


def _get_state(request: Request) -> dict:
    return getattr(request.app.state, "shared_state", {})


def _get_pipeline(request: Request):
    return getattr(request.app.state, "pipeline", None)


# ---------------------------------------------------------------------------
# GET /api/settings
# ---------------------------------------------------------------------------

@router.get("")
async def get_settings(request: Request):
    """Return current runtime settings."""
    state = _get_state(request)
    return {
        "overlay_mode":          state.get("overlay_mode", "brackets"),
        "app_mode":              state.get("app_mode", "college"),
        "debug_mode":            state.get("debug_mode", False),
        "similarity_threshold":  state.get("similarity_threshold", 0.45),
        "grace_period_seconds":  state.get("grace_period_seconds", 120.0),
    }


# ---------------------------------------------------------------------------
# POST /api/settings
# ---------------------------------------------------------------------------

@router.post("")
async def update_settings(body: SettingsUpdate, request: Request):
    """
    Partial settings update.
    Changes take effect immediately in the running pipeline.
    """
    state    = _get_state(request)
    pipeline = _get_pipeline(request)
    changed  = {}

    if body.overlay_mode is not None:
        if body.overlay_mode not in ("box", "brackets", "silhouette"):
            return {"error": f"Invalid overlay_mode: {body.overlay_mode!r}"}
        state["overlay_mode"] = body.overlay_mode
        if pipeline:
            pipeline.set_overlay_mode(body.overlay_mode)
        changed["overlay_mode"] = body.overlay_mode

    if body.app_mode is not None:
        if body.app_mode not in ("college", "office"):
            return {"error": f"Invalid app_mode: {body.app_mode!r}"}
        state["app_mode"] = body.app_mode
        if pipeline:
            pipeline.set_app_mode(body.app_mode)
        changed["app_mode"] = body.app_mode

    if body.debug_mode is not None:
        state["debug_mode"] = body.debug_mode
        if pipeline:
            pipeline.set_debug_mode(body.debug_mode)
        changed["debug_mode"] = body.debug_mode

    if body.similarity_threshold is not None:
        clamped = max(0.10, min(0.99, float(body.similarity_threshold)))
        state["similarity_threshold"] = clamped
        if pipeline and hasattr(pipeline, "set_similarity_threshold"):
            pipeline.set_similarity_threshold(clamped)
        changed["similarity_threshold"] = clamped

    if body.grace_period_seconds is not None:
        clamped_grace = max(5.0, min(3600.0, float(body.grace_period_seconds)))
        state["grace_period_seconds"] = clamped_grace
        if pipeline and hasattr(pipeline, "set_grace_period"):
            pipeline.set_grace_period(clamped_grace)
        changed["grace_period_seconds"] = clamped_grace

    logger.info("Settings updated: %s", changed)
    return {"status": "updated", "changed": changed}


# ---------------------------------------------------------------------------
# POST /api/settings/overlay
# ---------------------------------------------------------------------------

@router.post("/overlay")
async def set_overlay(body: OverlayModeRequest, request: Request):
    """Quick endpoint to toggle overlay render mode."""
    if body.mode not in ("box", "brackets", "silhouette"):
        return {"error": f"Invalid mode: {body.mode!r}. Use 'box', 'brackets', or 'silhouette'."}
    state = _get_state(request)
    state["overlay_mode"] = body.mode
    pipeline = _get_pipeline(request)
    if pipeline:
        pipeline.set_overlay_mode(body.mode)
    logger.info("Overlay mode → %s", body.mode)
    return {"status": "ok", "overlay_mode": body.mode}


# ---------------------------------------------------------------------------
# POST /api/settings/mode
# ---------------------------------------------------------------------------

@router.post("/mode")
async def set_mode(body: AppModeRequest, request: Request):
    """Quick endpoint to switch between college and office mode."""
    if body.mode not in ("college", "office"):
        return {"error": f"Invalid mode: {body.mode!r}. Use 'college' or 'office'."}
    state = _get_state(request)
    state["app_mode"] = body.mode
    pipeline = _get_pipeline(request)
    if pipeline:
        pipeline.set_app_mode(body.mode)
    logger.info("App mode → %s", body.mode)
    return {"status": "ok", "app_mode": body.mode}

