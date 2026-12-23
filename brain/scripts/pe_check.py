import sys
import os
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# Add CUDA dirs to PATH
import brain.core.cuda_init

venv_site = Path(sys.executable).parent.parent / "Lib" / "site-packages"
target_dll = venv_site / "onnxruntime" / "capi" / "onnxruntime_providers_cuda.dll"

def get_imported_dlls(pe_path):
    with open(pe_path, 'rb') as f:
        data = f.read()

    # DOS Header
    if data[:2] != b'MZ':
        return []
    e_lfanew = struct.unpack_from('<I', data, 0x3C)[0]

    # NT Header
    if data[e_lfanew:e_lfanew+4] != b'PE\x00\x00':
        return []

    # Optional Header
    opt_header_offset = e_lfanew + 24
    magic = struct.unpack_from('<H', data, opt_header_offset)[0]
    is_64 = (magic == 0x20b)

    import_dir_offset = opt_header_offset + (120 if is_64 else 104)
    import_rva, import_size = struct.unpack_from('<II', data, import_dir_offset)

    if import_rva == 0:
        return []

    # Section Headers
    num_sections = struct.unpack_from('<H', data, e_lfanew + 6)[0]
    section_headers_offset = opt_header_offset + (240 if is_64 else 224)

    def rva_to_offset(rva):
        for i in range(num_sections):
            sec_offset = section_headers_offset + i * 40
            v_size, v_addr, r_size, r_addr = struct.unpack_from('<IIII', data, sec_offset + 8)
            if v_addr <= rva < v_addr + max(v_size, r_size):
                return rva - v_addr + r_addr
        return None

    import_offset = rva_to_offset(import_rva)
    if import_offset is None:
        return []

    dlls = []
    idx = import_offset
    while True:
        original_first_thunk, time_stamp, forwarder_chain, name_rva, first_thunk = struct.unpack_from('<IIIII', data, idx)
        if name_rva == 0:
            break
        name_offset = rva_to_offset(name_rva)
        if name_offset is not None:
            dll_name = b""
            c = name_offset
            while data[c] != 0:
                dll_name += bytes([data[c]])
                c += 1
            dlls.append(dll_name.decode('utf-8', errors='ignore'))
        idx += 20
    return dlls

dlls = get_imported_dlls(target_dll)
print(f"=== Direct imports of {target_dll.name} ===")
import ctypes
for d in dlls:
    try:
        h = ctypes.WinDLL(d)
        print(f"  {d:35s} : OK")
    except Exception as e:
        print(f"  {d:35s} : FAILED ({e})")
