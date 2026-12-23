"""
Deep CUDA EP diagnostic - checks DLL loading of onnxruntime_providers_cuda.dll
"""
import os
import sys
import ctypes
from pathlib import Path

# Add all nvidia bin dirs to PATH first
venv_site = Path(sys.executable).parent.parent / "Lib" / "site-packages"
nvidia_root = venv_site / "nvidia"
added = []
if nvidia_root.exists():
    for pkg_dir in nvidia_root.iterdir():
        for subdir in ["bin", "lib"]:
            bin_dir = pkg_dir / subdir
            if bin_dir.exists():
                path_str = str(bin_dir)
                if path_str not in os.environ.get("PATH", ""):
                    os.environ["PATH"] = path_str + os.pathsep + os.environ["PATH"]
                    added.append(path_str)

print(f"Added {len(added)} CUDA dirs to PATH:")
for p in added:
    print(f"  {p}")
    dlls = list(Path(p).glob("*.dll"))
    for d in dlls[:8]:
        print(f"    -> {d.name}")

print("\n=== Checking key DLLs loadable ===")
key_dlls = [
    "cudart64_12.dll",
    "cublas64_12.dll",
    "cublasLt64_12.dll",
    "cudnn64_9.dll",
    "cudnn_ops64_9.dll",
    "cudnn_cnn64_9.dll",
]

for dll in key_dlls:
    try:
        h = ctypes.WinDLL(dll)
        print(f"  {dll:35s} LOADED OK (handle={h._handle})")
    except OSError as e:
        print(f"  {dll:35s} FAILED: {e}")

print("\n=== Trying to load ORT CUDA provider DLL directly ===")
ort_cuda_dll = venv_site / "onnxruntime" / "capi" / "onnxruntime_providers_cuda.dll"
try:
    h = ctypes.WinDLL(str(ort_cuda_dll))
    print(f"  onnxruntime_providers_cuda.dll LOADED OK")
except OSError as e:
    print(f"  onnxruntime_providers_cuda.dll FAILED: {e}")

print("\n=== ORT providers after path fix ===")
import onnxruntime as ort
print(f"  Available: {ort.get_available_providers()}")

