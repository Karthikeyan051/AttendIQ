import os
import sys

print("=== CUDA DLL Diagnostic ===\n")

path_dirs = os.environ.get("PATH", "").split(os.pathsep)

target_dlls = [
    "cudart64_12.dll",
    "cudart64_120.dll",
    "cudart64_130.dll",
    "nvcuda.dll",
    "cublas64_12.dll",
    "cudnn64_8.dll",
    "cudnn64_9.dll",
]

for dll in target_dlls:
    found_at = None
    for d in path_dirs:
        full = os.path.join(d, dll)
        if os.path.exists(full):
            found_at = full
            break
    status = f"FOUND at {found_at}" if found_at else "NOT FOUND in PATH"
    print(f"  {dll:30s} : {status}")

print("\n=== Checking common CUDA paths ===\n")
common_paths = [
    r"C:\Windows\System32",
    r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.0\bin",
    r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.4\bin",
    r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.0\bin",
]
for p in common_paths:
    if os.path.exists(p):
        dlls_found = [f for f in os.listdir(p) if f.startswith("cudart")]
        print(f"  {p}")
        print(f"    cudart files: {dlls_found if dlls_found else 'none'}")

print("\n=== CUDA env vars ===\n")
for k, v in os.environ.items():
    if "CUDA" in k.upper() or "NVIDIA" in k.upper():
        print(f"  {k} = {v}")

print("\n=== ORT CUDA session test ===\n")
try:
    import onnxruntime as ort
    sess_opts = ort.SessionOptions()
    # Try creating an inference session with CUDA EP using a tiny dummy model
    providers = [("CUDAExecutionProvider", {"device_id": 0}), "CPUExecutionProvider"]
    # We can't easily create a session without a model file, so just check
    print(f"  get_all_providers count: {len(ort.get_all_providers())}")
    print(f"  CUDAExecutionProvider in all: {'CUDAExecutionProvider' in ort.get_all_providers()}")
    print(f"  CUDAExecutionProvider in available: {'CUDAExecutionProvider' in ort.get_available_providers()}")
except Exception as e:
    print(f"  Error: {e}")

