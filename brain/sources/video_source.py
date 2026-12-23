"""
Video Source Abstraction Layer.
Provides a unified interface for reading video frames from:
  1. Laptop Webcam
  2. Recorded Video File (Replay mode)
  3. RTSP Network Stream (Phase 3B CCTV)

The pipeline never accesses cv2.VideoCapture directly.
All sources return:
  (frame: np.ndarray, timestamp: datetime, frame_index: int)
"""

import cv2
import time
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterator, Optional, Tuple
import numpy as np


class VideoSource(ABC):
    """Abstract base class for all video sources."""

    @abstractmethod
    def read(self) -> Tuple[bool, Optional[np.ndarray], datetime, int]:
        """
        Read the next frame.
        Returns:
            (success: bool, frame: np.ndarray, timestamp: datetime, frame_index: int)
        """
        pass

    @abstractmethod
    def release(self):
        """Release underlying video capture hardware or file handle."""
        pass

    @property
    @abstractmethod
    def fps(self) -> float:
        """Nominal frames per second of the source."""
        pass

    @property
    @abstractmethod
    def resolution(self) -> Tuple[int, int]:
        """(width, height) of the video feed."""
        pass

    def __iter__(self):
        return self

    def __next__(self):
        ok, frame, ts, idx = self.read()
        if not ok or frame is None:
            raise StopIteration
        return frame, ts, idx

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.release()


class WebcamSource(VideoSource):
    """
    Live Webcam capture source.
    Timestamps reflect real system time at the moment of capture.
    """

    def __init__(self, device_id: int = 0, width: int = 640, height: int = 480):
        self.device_id = device_id
        self._cap = cv2.VideoCapture(device_id)
        if not self._cap.isOpened():
            # Fallback to DirectShow on Windows if default backend fails
            self._cap = cv2.VideoCapture(device_id, cv2.CAP_DSHOW)

        if not self._cap.isOpened():
            raise RuntimeError(f"Could not open webcam device index {device_id}")

        if width and height:
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

        self._fps = self._cap.get(cv2.CAP_PROP_FPS) or 30.0
        self._width = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or width
        self._height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or height
        self._frame_count = 0

    def read(self) -> Tuple[bool, Optional[np.ndarray], datetime, int]:
        ret, frame = self._cap.read()
        now = datetime.now()
        if not ret or frame is None:
            return False, None, now, self._frame_count

        self._frame_count += 1
        return True, frame, now, self._frame_count

    def release(self):
        if self._cap and self._cap.isOpened():
            self._cap.release()

    @property
    def fps(self) -> float:
        return self._fps

    @property
    def resolution(self) -> Tuple[int, int]:
        return (self._width, self._height)


class FileSource(VideoSource):
    """
    Recorded Video File playback source (Replay Mode).
    Simulates real-world recording time by starting from `start_time`
    and advancing by 1/FPS seconds per frame.
    Supports real-time pace or fast-forward processing.
    """

    def __init__(self, file_path: str, start_time: Optional[datetime] = None, real_time: bool = False):
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Video file not found: {file_path}")

        self.file_path = str(path)
        self._cap = cv2.VideoCapture(self.file_path)
        if not self._cap.isOpened():
            raise RuntimeError(f"Could not open video file: {file_path}")

        self._fps = self._cap.get(cv2.CAP_PROP_FPS) or 25.0
        self._width = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self._height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self._total_frames = int(self._cap.get(cv2.CAP_PROP_FRAME_COUNT))

        self.start_time = start_time or datetime.now()
        self.real_time = real_time
        self._frame_count = 0
        self._frame_duration = 1.0 / self._fps
        self._last_wall_time = None

    def read(self) -> Tuple[bool, Optional[np.ndarray], datetime, int]:
        if self.real_time and self._last_wall_time is not None:
            elapsed = time.time() - self._last_wall_time
            sleep_needed = self._frame_duration - elapsed
            if sleep_needed > 0:
                time.sleep(sleep_needed)

        self._last_wall_time = time.time()
        ret, frame = self._cap.read()
        if not ret or frame is None:
            return False, None, self.start_time, self._frame_count

        # Virtual recording timestamp
        virtual_ts = self.start_time + timedelta(seconds=self._frame_count * self._frame_duration)
        self._frame_count += 1
        return True, frame, virtual_ts, self._frame_count

    def release(self):
        if self._cap and self._cap.isOpened():
            self._cap.release()

    @property
    def fps(self) -> float:
        return self._fps

    @property
    def resolution(self) -> Tuple[int, int]:
        return (self._width, self._height)

    @property
    def total_frames(self) -> int:
        return self._total_frames


def create_video_source(config: dict) -> VideoSource:
    """Factory function to instantiate source from config dictionary."""
    src_cfg = config.get("source", {})
    src_type = src_cfg.get("type", "webcam").lower()

    if src_type == "webcam":
        dev_id = src_cfg.get("webcam_device_id", 0)
        return WebcamSource(device_id=dev_id)
    elif src_type == "file":
        fpath = src_cfg.get("file_path", "")
        st_str = src_cfg.get("file_start_time", "")
        start_dt = datetime.fromisoformat(st_str) if st_str else None
        return FileSource(file_path=fpath, start_time=start_dt)
    else:
        raise ValueError(f"Unsupported source type: {src_type}")

