"""
Face Detection and Feature Extraction Engine.
Wraps InsightFace SCRFD (detector) and ArcFace (embedder) with GPU acceleration.
"""

from typing import List, Optional
from dataclasses import dataclass
from pathlib import Path
import numpy as np

# Boot CUDA environment first
import brain.core.cuda_init
from insightface.app import FaceAnalysis

from brain.core.quality import FaceQualityGate, QualityResult


@dataclass
class DetectedFace:
    bbox: np.ndarray             # [x1, y1, x2, y2]
    score: float                 # Detection confidence
    kps: np.ndarray              # 5 landmarks: left eye, right eye, nose, left mouth, right mouth
    embedding: Optional[np.ndarray]  # 512-dim L2-normalized vector (None if quality failed)
    quality: QualityResult       # Result of the quality gate check


class FaceEngine:
    """
    Unified face detection and recognition engine.
    Loads models from local project directory (`data/models/buffalo_l/`)
    and runs them on NVIDIA GPU via ONNX Runtime CUDA Execution Provider.
    """

    def __init__(
        self,
        model_name: str = "buffalo_l",
        models_root: str = "data",
        det_size: tuple = (640, 640),
        quality_gate: Optional[FaceQualityGate] = None,
        ctx_id: int = 0,
    ):
        self.quality_gate = quality_gate or FaceQualityGate()
        self.det_size = det_size

        # Load only detection and recognition to optimize memory & startup time
        self.app = FaceAnalysis(
            name=model_name,
            root=models_root,
            allowed_modules=["detection", "recognition"],
            providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
        )
        self.app.prepare(ctx_id=ctx_id, det_size=det_size)

        # Warm up both GPU sessions so the user UI never freezes
        try:
            dummy = np.zeros((640, 640, 3), dtype=np.uint8)
            self.app.get(dummy)
            rec = self.app.models.get("recognition")
            if rec is not None:
                rec.get_feat(np.zeros((112, 112, 3), dtype=np.uint8))
        except Exception:
            pass

    def process_frame(self, frame: np.ndarray) -> List[DetectedFace]:
        """
        Process a single image or video frame:
          1. Detect all faces and landmarks.
          2. Evaluate each face through the Quality Gate.
          3. For faces passing quality, extract and normalize 512-D ArcFace embeddings.
        Returns:
            List of DetectedFace objects.
        """
        raw_faces = self.app.get(frame)
        results = []

        for f in raw_faces:
            bbox = f.bbox.astype(np.float32)
            score = float(f.det_score)
            kps = f.kps.astype(np.float32)

            # Evaluate quality gate
            q_res = self.quality_gate.evaluate(frame, bbox, kps)

            embedding = None
            if q_res.passed and f.embedding is not None:
                # Ensure L2 normalization
                emb = f.embedding.astype(np.float32)
                norm = np.linalg.norm(emb)
                if norm > 0:
                    emb = emb / norm
                embedding = emb

            results.append(
                DetectedFace(
                    bbox=bbox,
                    score=score,
                    kps=kps,
                    embedding=embedding,
                    quality=q_res,
                )
            )

        return results

