"""
Final CUDA EP fix test - preload all CUDA DLLs with ctypes before importing onnxruntime
"""
import sys
import os
import ctypes
from pathlib import Path

venv_site = Path(sys.executable).parent.parent / "Lib" / "site-packages"

# Step 1: Register all dirs with add_dll_directory
nvidia_root = venv_site / "nvidia"
dll_dirs = []
for pkg_dir in nvidia_root.iterdir():
    for subdir in ["bin"]:
        d = pkg_dir / subdir
        if d.exists() and any(d.glob("*.dll")):
            os.add_dll_directory(str(d))
            dll_dirs.append(d)

print(f"Registered {len(dll_dirs)} dirs")

# Step 2: Explicitly preload each CUDA DLL by full path
load_order = [
    "nvidia/cuda_runtime/bin/cudart64_12.dll",
    "nvidia/cublas/bin/cublasLt64_12.dll",
    "nvidia/cublas/bin/cublas64_12.dll",
    "nvidia/cudnn/bin/cudnn_ops64_9.dll",
    "nvidia/cudnn/bin/cudnn_cnn64_9.dll",
    "nvidia/cudnn/bin/cudnn_adv64_9.dll",
    "nvidia/cudnn/bin/cudnn_graph64_9.dll",
    "nvidia/cudnn/bin/cudnn_heuristic64_9.dll",
    "nvidia/cudnn/bin/cudnn64_9.dll",
]

for rel in load_order:
    full = venv_site / rel
    if full.exists():
        try:
            ctypes.WinDLL(str(full))
            print(f"  LOADED: {full.name}")
        except OSError as e:
            print(f"  FAILED: {full.name} -> {e}")
    else:
        print(f"  MISSING: {rel}")

# Step 3: Now import onnxruntime
print("\nImporting onnxruntime...")
import onnxruntime as ort
providers = ort.get_available_providers()
print(f"Available providers: {providers}")
cuda_ok = "CUDAExecutionProvider" in providers
print(f"CUDA EP available: {cuda_ok}")

