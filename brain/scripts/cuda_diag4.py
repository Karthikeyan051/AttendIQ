"""
Check why onnxruntime_providers_cuda.dll fails to load even when CUDA DLLs are present
"""
import sys
import os
import ctypes
from pathlib import Path

venv_site = Path(sys.executable).parent.parent / "Lib" / "site-packages"
nvidia_root = venv_site / "nvidia"

# Register dirs + preload all CUDA DLLs first
for pkg_dir in nvidia_root.iterdir():
    for subdir in ["bin"]:
        d = pkg_dir / subdir
        if d.exists() and any(d.glob("*.dll")):
            os.add_dll_directory(str(d))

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
        except OSError as e:
            print(f"FAILED pre-load {full.name}: {e}")

# Now try loading the ORT CUDA provider DLL with detailed error
ort_capi = venv_site / "onnxruntime" / "capi"
os.add_dll_directory(str(ort_capi))

print("Trying to load onnxruntime_providers_cuda.dll...")
cuda_dll = ort_capi / "onnxruntime_providers_cuda.dll"
try:
    h = ctypes.WinDLL(str(cuda_dll))
    print(f"SUCCESS: loaded {cuda_dll.name}")
except OSError as e:
    print(f"FAILED: {e}")
    # Try with more verbose Windows error info
    import subprocess
    result = subprocess.run(
        ["dumpbin", "/dependents", str(cuda_dll)],
        capture_output=True, text=True
    )
    if result.returncode == 0:
        print("\nDependencies from dumpbin:")
        print(result.stdout[:3000])
    else:
        print("(dumpbin not available)")

# Check if it's a CUDA version issue by looking at what version ORT was built against
print("\nChecking ORT build info...")
import onnxruntime as ort
print(f"ORT version: {ort.__version__}")
build_info = getattr(ort, 'get_build_info', None)
if build_info:
    print(f"Build info: {build_info()}")

# Try explicitly registering the CUDA provider
print("\nTrying explicit CUDA provider registration...")
try:
    ort.preload_dlls(True)
    print("preload_dlls succeeded")
except Exception as e:
    print(f"preload_dlls: {e}")

