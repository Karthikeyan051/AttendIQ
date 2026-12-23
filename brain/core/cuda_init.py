"""
CUDA Environment Initializer for Windows.
Automatically registers and preloads NVIDIA pip CUDA 12/cuDNN DLLs
before onnxruntime or PyTorch are imported.
"""
import sys
import os
import ctypes
from pathlib import Path

# Disable all online checks and auto-updates for offline instant startup
os.environ["YOLO_OFFLINE"] = "True"
os.environ["SETTINGS_OFFLINE"] = "True"

def setup_cuda_env():
    """Register CUDA DLL directories and preload essential libraries."""
    venv_site = Path(sys.executable).parent.parent / "Lib" / "site-packages"
    
    # 1. Register onnxruntime/capi directory for onnxruntime_providers_shared.dll
    ort_capi = venv_site / "onnxruntime" / "capi"
    if ort_capi.exists() and hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(str(ort_capi))
        except Exception:
            pass
    if ort_capi.exists() and str(ort_capi) not in os.environ.get("PATH", ""):
        os.environ["PATH"] = str(ort_capi) + os.pathsep + os.environ.get("PATH", "")

    # 2. Register all nvidia pip package bin/lib directories
    nvidia_root = venv_site / "nvidia"
    if not nvidia_root.exists():
        return False

    if hasattr(os, "add_dll_directory"):
        for pkg_dir in nvidia_root.iterdir():
            for subdir in ["bin", "lib"]:
                d = pkg_dir / subdir
                if d.exists() and any(d.glob("*.dll")):
                    try:
                        os.add_dll_directory(str(d))
                    except Exception:
                        pass

    # 3. Add bin dirs to PATH as fallback
    for pkg_dir in nvidia_root.iterdir():
        d = pkg_dir / "bin"
        if d.exists() and str(d) not in os.environ.get("PATH", ""):
            os.environ["PATH"] = str(d) + os.pathsep + os.environ.get("PATH", "")

    # 4. Explicitly preload key CUDA, cuDNN & cuFFT DLLs in dependency order
    load_order = [
        "nvidia/cuda_runtime/bin/cudart64_12.dll",
        "nvidia/cublas/bin/cublasLt64_12.dll",
        "nvidia/cublas/bin/cublas64_12.dll",
        "nvidia/cufft/bin/cufft64_11.dll",
        "nvidia/curand/bin/curand64_10.dll",
        "nvidia/cudnn/bin/cudnn_ops64_9.dll",
        "nvidia/cudnn/bin/cudnn_cnn64_9.dll",
        "nvidia/cudnn/bin/cudnn_adv64_9.dll",
        "nvidia/cudnn/bin/cudnn_graph64_9.dll",
        "nvidia/cudnn/bin/cudnn_heuristic64_9.dll",
        "nvidia/cudnn/bin/cudnn64_9.dll",
        "onnxruntime/capi/onnxruntime_providers_shared.dll",
    ]

    for rel in load_order:
        full_path = venv_site / rel
        if full_path.exists():
            try:
                ctypes.WinDLL(str(full_path))
            except Exception:
                pass

    return True

# Run immediately upon import
setup_cuda_env()
