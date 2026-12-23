"""
High-performance YOLO Person Detector.
Uses ONNX Runtime with CUDAExecutionProvider for ~18ms GPU inference on Windows/RTX,
falling back to Ultralytics YOLO if ONNX model is missing.
"""
from pathlib import Path
from typing import List
import cv2
import numpy as np
import logging
import onnxruntime as ort

import brain.core.cuda_init  # Ensure CUDA DLLs are registered

logger = logging.getLogger(__name__)


class YoloDetector:
    """
    Unified YOLO person detector.
    Prefers ONNX Runtime GPU (CUDAExecutionProvider) for maximum throughput (30+ FPS).
    """

    def __init__(
        self,
        model_path: str = "yolov8s.onnx",
        conf_thresh: float = 0.40,
        iou_thresh: float = 0.45,
    ):
        self.conf_thresh = conf_thresh
        self.iou_thresh = iou_thresh
        self.model_path = Path(model_path)
        self.use_onnx = False
        self._sess = None
        self._input_name = None
        self._yolo_fallback = None

        if self.model_path.suffix.lower() == ".onnx" and self.model_path.exists():
            try:
                providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
                self._sess = ort.InferenceSession(str(self.model_path), providers=providers)
                self._input_name = self._sess.get_inputs()[0].name
                self.use_onnx = True
                active_providers = self._sess.get_providers()
                logger.info("YoloDetector initialized with ONNX Runtime. Providers: %s", active_providers)
            except Exception as e:
                logger.warning("Failed to initialize ONNX session (%s). Falling back to Ultralytics.", e)

        if not self.use_onnx:
            from ultralytics import YOLO
            pt_path = self.model_path.with_suffix(".pt")
            if not pt_path.exists():
                pt_path = Path("yolov8s.pt")
            self._yolo_fallback = YOLO(str(pt_path))
            logger.info("YoloDetector initialized with Ultralytics fallback.")

    def detect_persons(self, frame: np.ndarray) -> List[np.ndarray]:
        """
        Detect upper-body/persons in frame.
        Returns:
            List of [x1, y1, x2, y2] bounding boxes as np.float32 arrays.
        """
        if not self.use_onnx:
            results = self._yolo_fallback(frame, conf=self.conf_thresh, verbose=False)
            boxes = []
            for r in results:
                for box, cls in zip(r.boxes.xyxy.cpu().numpy(), r.boxes.cls.cpu().numpy()):
                    if int(cls) == 0:  # class 0 = person
                        boxes.append(box.astype(np.float32))
            return boxes

        # ── Fast ONNX Pipeline with CUDA ─────────────────────────────────────
        h, w = frame.shape[:2]
        scale = min(640.0 / h, 640.0 / w)
        nh, nw = int(h * scale), int(w * scale)
        resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR)

        canvas = np.zeros((640, 640, 3), dtype=np.uint8)
        pad_x = (640 - nw) // 2
        pad_y = (640 - nh) // 2
        canvas[pad_y:pad_y + nh, pad_x:pad_x + nw] = resized

        # BGR -> RGB -> [1, 3, 640, 640] normalized float32
        blob = canvas[:, :, ::-1].transpose(2, 0, 1).astype(np.float32) * (1.0 / 255.0)
        blob = np.expand_dims(blob, axis=0)

        outputs = self._sess.run(None, {self._input_name: blob})[0]  # shape: (1, 84, 8400)
        preds = outputs[0].transpose(1, 0)  # shape: (8400, 84)

        # Class 0 (person) is at column 4
        person_scores = preds[:, 4]
        mask = person_scores >= self.conf_thresh
        if not np.any(mask):
            return []

        selected = preds[mask]
        scores = person_scores[mask]

        cx, cy, bw, bh = selected[:, 0], selected[:, 1], selected[:, 2], selected[:, 3]
        x1 = (cx - bw * 0.5 - pad_x) / scale
        y1 = (cy - bh * 0.5 - pad_y) / scale
        x2 = (cx + bw * 0.5 - pad_x) / scale
        y2 = (cy + bh * 0.5 - pad_y) / scale

        boxes_xywh = np.stack([x1, y1, x2 - x1, y2 - y1], axis=1).tolist()
        indices = cv2.dnn.NMSBoxes(boxes_xywh, scores.tolist(), self.conf_thresh, self.iou_thresh)

        final_boxes: List[np.ndarray] = []
        if len(indices) > 0:
            for i in np.array(indices).flatten():
                bx, by, bw_b, bh_b = boxes_xywh[i]
                final_boxes.append(
                    np.array(
                        [
                            max(0.0, bx),
                            max(0.0, by),
                            min(float(w), bx + bw_b),
                            min(float(h), by + bh_b),
                        ],
                        dtype=np.float32,
                    )
                )

        return final_boxes

