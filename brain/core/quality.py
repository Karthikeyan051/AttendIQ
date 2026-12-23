"""
Face Quality Gating Module.
Filters out noisy, blurry, microscopic, or extreme-angle faces BEFORE recognition.
Faces that fail quality checks are still counted in the head count,
but marked 'detected, not recognizable' to avoid false recognitions.
"""

import cv2
import math
import numpy as np
from dataclasses import dataclass
from typing import Tuple, Dict, Any, Optional


@dataclass
class QualityResult:
    passed: bool
    reason: str
    details: Dict[str, Any]


class FaceQualityGate:
    """
    Evaluates face crops and landmarks against configurable thresholds:
      1. Minimum width in pixels
      2. Sharpness (Laplacian variance)
      3. Head Pose (Yaw and Pitch estimated from 5 landmarks)
      4. Edge Clipping (Face truncated by frame boundary)
    """

    def __init__(
        self,
        min_width_px: int = 80,
        min_laplacian_var: float = 50.0,
        max_yaw_deg: float = 35.0,
        max_pitch_deg: float = 30.0,
        max_edge_clip_ratio: float = 0.10,
        camera_tilt_deg: float = 25.0,
    ):
        self.min_width_px = min_width_px
        self.min_laplacian_var = min_laplacian_var
        self.max_yaw_deg = max_yaw_deg
        self.max_pitch_deg = max_pitch_deg
        self.max_edge_clip_ratio = max_edge_clip_ratio
        self.camera_tilt_deg = camera_tilt_deg

    def evaluate(
        self,
        frame: np.ndarray,
        bbox: np.ndarray,
        kps: Optional[np.ndarray] = None,
    ) -> QualityResult:
        """
        Evaluate a detected face.
        Args:
            frame: Full frame image (H, W, 3)
            bbox: Bounding box [x1, y1, x2, y2]
            kps: 5 facial landmarks [[x, y], ...] (left eye, right eye, nose, left mouth, right mouth)
        """
        h_frame, w_frame = frame.shape[:2]
        x1, y1, x2, y2 = bbox[:4]
        width = x2 - x1
        height = y2 - y1

        details = {
            "width": float(width),
            "height": float(height),
            "laplacian_var": 0.0,
            "yaw": 0.0,
            "pitch": 0.0,
            "edge_clip_ratio": 0.0,
        }

        # 1. Size Check
        if width < self.min_width_px:
            return QualityResult(
                passed=False,
                reason=f"Face too small ({int(width)}px < {self.min_width_px}px)",
                details=details,
            )

        # 2. Edge Clipping Check
        # Calculate how much of the bounding box is outside the frame
        box_area = max(1.0, width * height)
        in_x1 = max(0.0, x1)
        in_y1 = max(0.0, y1)
        in_x2 = min(float(w_frame), x2)
        in_y2 = min(float(h_frame), y2)
        in_w = max(0.0, in_x2 - in_x1)
        in_h = max(0.0, in_y2 - in_y1)
        inside_area = in_w * in_h
        clip_ratio = 1.0 - (inside_area / box_area)
        details["edge_clip_ratio"] = float(clip_ratio)

        if clip_ratio > self.max_edge_clip_ratio:
            return QualityResult(
                passed=False,
                reason=f"Face clipped by frame edge ({clip_ratio*100:.1f}%)",
                details=details,
            )

        # Crop face for blur calculation
        crop_x1 = max(0, int(x1))
        crop_y1 = max(0, int(y1))
        crop_x2 = min(w_frame, int(x2))
        crop_y2 = min(h_frame, int(y2))
        face_crop = frame[crop_y1:crop_y2, crop_x1:crop_x2]

        if face_crop.size == 0:
            return QualityResult(passed=False, reason="Empty face crop", details=details)

        # 3. Blur Check (Laplacian Variance)
        gray_crop = cv2.cvtColor(face_crop, cv2.COLOR_BGR2GRAY)
        lap_var = cv2.Laplacian(gray_crop, cv2.CV_64F).var()
        details["laplacian_var"] = float(lap_var)

        if lap_var < self.min_laplacian_var:
            return QualityResult(
                passed=False,
                reason=f"Face too blurry (score {lap_var:.1f} < {self.min_laplacian_var})",
                details=details,
            )

        # 4. Head Pose Estimation (Yaw & Pitch from 5 landmarks)
        if kps is not None and len(kps) >= 5:
            # kps: 0=left eye, 1=right eye, 2=nose, 3=left mouth, 4=right mouth
            le, re, nose = kps[0], kps[1], kps[2]
            lm, rm = kps[3], kps[4]

            # Eye distance
            eye_dist = np.linalg.norm(re - le)
            if eye_dist > 0:
                # Yaw: asymmetry of nose between left and right eye x-coordinates
                d_le_nose = nose[0] - le[0]
                d_re_nose = re[0] - nose[0]
                yaw_ratio = (d_le_nose - d_re_nose) / eye_dist
                # Approximate degrees (ratio 0 = frontal 0 deg, ratio 1.0 ~= 55 deg)
                yaw_deg = abs(yaw_ratio * 55.0)
                details["yaw"] = float(yaw_deg)

                if yaw_deg > self.max_yaw_deg:
                    return QualityResult(
                        passed=False,
                        reason=f"Head turned too far (yaw {yaw_deg:.1f}° > {self.max_yaw_deg}°)",
                        details=details,
                    )

                # Pitch: vertical offset of nose relative to eye-mouth vertical midpoint
                eye_y = (le[1] + re[1]) / 2.0
                mouth_y = (lm[1] + rm[1]) / 2.0
                face_height = mouth_y - eye_y
                if face_height > 0:
                    ideal_nose_y = eye_y + 0.55 * face_height
                    pitch_ratio = (nose[1] - ideal_nose_y) / face_height
                    raw_pitch_deg = pitch_ratio * 45.0
                    # Compensate for camera ceiling mounting tilt
                    compensated_pitch_deg = abs(raw_pitch_deg - (self.camera_tilt_deg * 0.5))
                    details["pitch"] = float(compensated_pitch_deg)
                    details["raw_pitch"] = float(abs(raw_pitch_deg))

                    if compensated_pitch_deg > self.max_pitch_deg:
                        return QualityResult(
                            passed=False,
                            reason=f"Head tilted too far (pitch {compensated_pitch_deg:.1f}° > {self.max_pitch_deg}°)",
                            details=details,
                        )

        return QualityResult(passed=True, reason="Pass", details=details)

