import sys
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import ctypes
import brain.core.cuda_init

venv_site = Path(sys.executable).parent.parent / "Lib" / "site-packages"
cuda_provider = venv_site / "onnxruntime" / "capi" / "onnxruntime_providers_cuda.dll"

print("Trying ctypes.WinDLL(str(cuda_provider))...")
try:
    dll = ctypes.WinDLL(str(cuda_provider))
    print("SUCCESS! onnxruntime_providers_cuda.dll loaded directly.")
except Exception as e:
    print(f"FAILED direct load: {e}")

# Also test onnxruntime InferenceSession directly with CUDAExecutionProvider
import onnxruntime as ort
print("ORT Available providers:", ort.get_available_providers())

# Try creating a dummy session
import numpy as np
import onnx
from onnx import helper, TensorProto

node = helper.make_node('Relu', ['X'], ['Y'])
graph = helper.make_graph([node], 'test', [helper.make_tensor_value_info('X', TensorProto.FLOAT, [1, 2])], [helper.make_tensor_value_info('Y', TensorProto.FLOAT, [1, 2])])
model = helper.make_model(graph)
model_bytes = model.SerializeToString()

opts = ort.SessionOptions()
try:
    sess = ort.InferenceSession(model_bytes, opts, providers=['CUDAExecutionProvider'])
    print("InferenceSession with CUDAExecutionProvider succeeded!")
    print("Actual active provider:", sess.get_providers())
except Exception as e:
    print("InferenceSession CUDA failed:", e)
