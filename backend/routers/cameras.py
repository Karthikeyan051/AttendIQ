"""
Camera Management & Source Switcher Router — /api/cameras
Allows hot-swapping between laptop webcam, Phone Link (Camera 1), USB cameras,
or local Wi-Fi streams (IP Webcam / RTSP) with zero server restart.
"""
import logging
from pathlib import Path
from typing import Optional, List
import cv2
import yaml
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel

logger = logging.getLogger(__name__)
router = APIRouter()

CONFIG_PATH = Path(__file__).resolve().parents[2] / "configs" / "config.yaml"


class CameraInfo(BaseModel):
    id: int
    name: str
    is_active: bool = False


class CameraSwitchRequest(BaseModel):
    source_type: str = "webcam"  # "webcam" | "stream" | "file"
    device_id: Optional[int] = 0
    stream_url: Optional[str] = ""


def _detect_connected_cameras() -> List[dict]:
    """
    Return available Windows video capture options safely without opening
    or interfering with the active hardware stream.
    """
    return [
        {"id": 0, "name": "Camera 0 (Integrated / Primary)"},
        {"id": 1, "name": "Camera 1 (Phone Link / External)"},
        {"id": 2, "name": "Camera 2 (USB / Secondary)"},
    ]


@router.get("")
async def list_cameras(request: Request):
    """List available cameras and active source info without hardware collision."""
    pipeline = getattr(request.app.state, "pipeline", None)
    cur_info = {"type": "webcam", "device_id": 0, "stream_url": ""}
    if pipeline and hasattr(pipeline, "get_source_info"):
        cur_info = pipeline.get_source_info()

    cameras = _detect_connected_cameras()
    # Mark which one is currently active
    for cam in cameras:
        cam["is_active"] = (cur_info.get("type") == "webcam" and cam["id"] == cur_info.get("device_id", 0))

    return {
        "cameras": cameras,
        "current": cur_info,
    }


@router.post("/switch")
async def switch_camera(req: CameraSwitchRequest, request: Request):
    """Hot-swap the video stream to another camera or network URL."""
    pipeline = getattr(request.app.state, "pipeline", None)
    if not pipeline or not hasattr(pipeline, "switch_source"):
        raise HTTPException(status_code=503, detail="Pipeline runner is not ready")

    device_id = req.device_id if req.device_id is not None else 0
    if device_id < 0 or device_id > 10:
        raise HTTPException(status_code=400, detail="device_id must be between 0 and 10")
    stream_url = (req.stream_url or "").strip()
    if stream_url and not stream_url.startswith(("http://", "https://", "rtsp://")):
        raise HTTPException(status_code=400, detail="stream_url must start with http://, https://, or rtsp://")
    src_type = req.source_type or ("stream" if stream_url else "webcam")

    success = pipeline.switch_source(
        src_type=src_type,
        device_id=device_id,
        stream_url=stream_url,
    )

    if not success:
        raise HTTPException(status_code=400, detail="Could not open the selected camera source")

    # Persist choice in configs/config.yaml
    try:
        if CONFIG_PATH.exists():
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = yaml.safe_load(f) or {}
            if "source" not in cfg:
                cfg["source"] = {}
            cfg["source"]["type"] = src_type
            cfg["source"]["webcam_device_id"] = device_id
            if stream_url:
                cfg["source"]["file_path"] = stream_url
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                yaml.safe_dump(cfg, f, default_flow_style=False)
    except Exception as e:
        logger.warning("Could not persist camera setting to config.yaml: %s", e)

    return {
        "success": True,
        "current": pipeline.get_source_info(),
    }

