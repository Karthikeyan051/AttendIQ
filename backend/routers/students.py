"""
Students & Staff / enrollment router — /api/students/*

Endpoints:
  GET    /api/students         → list all enrolled people (students and staff)
  GET    /api/students/{name}  → get one person's info
  POST   /api/students/enroll  → enroll a person directly from web dashboard
  DELETE /api/students/{name}  → remove an enrollment
"""

import base64
import json
import logging
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from fastapi import APIRouter, HTTPException, Request

from backend.models import PersonEnrollRequest

logger = logging.getLogger(__name__)
router = APIRouter()

_ENROLLMENTS_PATH = Path(__file__).resolve().parents[2] / "data" / "enrollments" / "enrollments.json"


def _load_enrollments() -> dict:
    """Load the enrollment JSON.  Returns {} if file missing or corrupt."""
    if not _ENROLLMENTS_PATH.exists():
        return {}
    try:
        with open(_ENROLLMENTS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        logger.warning("Could not read enrollments: %s", exc)
        return {}


def _save_enrollments(data: dict) -> None:
    """Persist enrollment JSON back to disk."""
    _ENROLLMENTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(_ENROLLMENTS_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def _format_student(name: str, info: object) -> dict:
    if isinstance(info, dict):
        embeddings = info.get("embeddings", [])
        enrolled_at = info.get("enrolled_at", "unknown")
        quality_scores = info.get("quality_scores", [])
        role = info.get("role", "student")
        department = info.get("department", "General")
        position = info.get("position", "Student")
        roll_or_id = info.get("roll_or_id", "")
    elif isinstance(info, list):
        embeddings = info
        enrolled_at = "enrolled"
        quality_scores = []
        role = "student"
        department = "General"
        position = "Student"
        roll_or_id = ""
    else:
        embeddings = []
        enrolled_at = "unknown"
        quality_scores = []
        role = "student"
        department = "General"
        position = "Student"
        roll_or_id = ""

    return {
        "name": name,
        "role": role,
        "department": department,
        "position": position,
        "roll_or_id": roll_or_id,
        "angle_count": len(embeddings),
        "enrolled_at": enrolled_at,
        "quality_scores": quality_scores,
    }


# ---------------------------------------------------------------------------
# GET /api/students
# ---------------------------------------------------------------------------

@router.get("")
async def list_students():
    """
    Returns a list of all enrolled people (students and staff) with metadata.
    Each entry includes: name, role, department, position, roll_or_id, angle_count.
    """
    data = _load_enrollments()
    result = [_format_student(name, info) for name, info in data.items()]
    result.sort(key=lambda x: (x["role"] != "staff", x["name"]))
    return {"students": result, "total": len(result)}


# ---------------------------------------------------------------------------
# GET /api/students/{name}
# ---------------------------------------------------------------------------

@router.get("/{name}")
async def get_student(name: str):
    """Return info for a single enrolled person."""
    data = _load_enrollments()
    if name not in data:
        raise HTTPException(status_code=404, detail=f"Person '{name}' not found.")
    return _format_student(name, data[name])


# ---------------------------------------------------------------------------
# POST /api/students/enroll
# ---------------------------------------------------------------------------

@router.post("/enroll")
async def enroll_person(body: PersonEnrollRequest, request: Request):
    """
    In-browser enrollment endpoint for both Students and Staff/Faculty.
    Accepts face snapshots from the browser, extracts ArcFace 512-D vectors,
    saves the profile with metadata, and hot-updates the live matcher store.
    """
    clean_name = body.name.strip()
    if not clean_name or len(clean_name) > 100 or "/" in clean_name or "\\" in clean_name:
        raise HTTPException(status_code=400, detail="Invalid name supplied.")
    if body.role not in ("student", "staff"):
        raise HTTPException(status_code=400, detail="Role must be 'student' or 'staff'.")
    if not body.snapshots or len(body.snapshots) > 10:
        raise HTTPException(status_code=400, detail="Provide between 1 and 10 face snapshots.")

    pipeline = getattr(request.app.state, "pipeline", None)
    if not pipeline or not hasattr(pipeline, "_engine") or not pipeline._engine:
        raise HTTPException(status_code=503, detail="AI engine is not initialized yet.")

    valid_embeddings: list[np.ndarray] = []
    for snap in body.snapshots:
        if "," in snap:
            snap = snap.split(",", 1)[1]
        try:
            img_bytes = base64.b64decode(snap)
            arr = np.frombuffer(img_bytes, dtype=np.uint8)
            frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if frame is None:
                continue

            faces = pipeline._engine.process_frame(frame)
            faces_with_emb = [f for f in faces if f.embedding is not None]
            if faces_with_emb:
                best_face = max(faces_with_emb, key=lambda f: f.score)
                valid_embeddings.append(best_face.embedding)
        except Exception as exc:
            logger.warning("Error processing snapshot during enrollment: %s", exc)

    if not valid_embeddings:
        raise HTTPException(
            status_code=400,
            detail="No clear face detected in the provided snapshots. Please ensure good lighting and face the camera directly.",
        )

    # Save to store and update live matcher in memory
    store = getattr(pipeline, "_matcher", None) and getattr(pipeline._matcher, "store", None)
    if store:
        store.add_person(
            name=clean_name,
            embeddings=valid_embeddings,
            role=body.role,
            department=body.department,
            position=body.position,
            roll_or_id=body.roll_or_id,
        )
    else:
        # Fallback to direct json file write
        data = _load_enrollments()
        data[clean_name] = {
            "role": body.role,
            "department": body.department,
            "position": body.position,
            "roll_or_id": body.roll_or_id,
            "enrolled_at": datetime.now().isoformat(),
            "embeddings": [e.tolist() for e in valid_embeddings],
        }
        _save_enrollments(data)

    logger.info("Enrolled '%s' (%s - %s) with %d face angles", clean_name, body.role, body.department, len(valid_embeddings))
    return {
        "status": "enrolled",
        "name": clean_name,
        "role": body.role,
        "department": body.department,
        "position": body.position,
        "angles_captured": len(valid_embeddings),
    }


# ---------------------------------------------------------------------------
# DELETE /api/students/{name}
# ---------------------------------------------------------------------------

@router.delete("/{name}")
async def delete_student(name: str, request: Request):
    """
    Remove a person's enrollment entirely.
    Immediately updates in-memory matcher and disk storage.
    """
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline and hasattr(pipeline, "_matcher") and pipeline._matcher:
        pipeline._matcher.store.delete_person(name)

    data = _load_enrollments()
    if name not in data:
        raise HTTPException(status_code=404, detail=f"Person '{name}' not found.")
    del data[name]
    _save_enrollments(data)
    logger.info("Deleted enrollment for '%s'", name)
    return {"status": "deleted", "name": name}

