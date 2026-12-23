import sys
from pathlib import Path
import traceback
import time
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import brain.core.cuda_init
import onnxruntime as ort

print("Step 1: Imports done", flush=True)

try:
    print("Step 2: Loading yolov8s.onnx with CUDAExecutionProvider...", flush=True)
    opts = ort.SessionOptions()
    opts.log_severity_level = 1  # Informative logging
    sess = ort.InferenceSession("yolov8s.onnx", sess_options=opts, providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
    print("Step 3: Session created. Active providers:", sess.get_providers(), flush=True)

    inputs = sess.get_inputs()
    for inp in inputs:
        print(f"Input: {inp.name}, shape: {inp.shape}, type: {inp.type}", flush=True)

    dummy = np.zeros((1, 3, 640, 640), dtype=np.float32)
    print("Step 4: Running sess.run...", flush=True)
    t0 = time.perf_counter()
    out = sess.run(None, {inputs[0].name: dummy})
    dt = time.perf_counter() - t0
    print(f"Step 5: Output shape: {out[0].shape}, time: {dt:.3f}s", flush=True)

except Exception as e:
    print("EXCEPTION OCCURRED:", flush=True)
    traceback.print_exc()

print("Script finished.", flush=True)

