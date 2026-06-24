"""Build the TRACE engine artifacts (Phase 7 wires this into the wheel build).

Steps (per TRACE_Technical_Design.md §2.1):
  1. Compile the native Hamming kernel:
       gcc -O3 -funroll-loops -shared -fPIC -o _sricp_hamming.so hamming_popcnt.c
     (.dll on Windows via MSVC/clang). Identical to the trace-engine-core/native build.
  2. Compile the Cython wrapper core.pyx -> core.c -> core.{so,pyd}. The wrapper calls
     the native kernel via ctypes (not a Cython C-link), so the C source is not embedded.
  3. Encrypt the compiled extension with tools/encrypt_blob.py -> _engine_blob.bin.

For the unprotected dev path the SDK loads the prebuilt native lib directly and does not
require steps 2-3; this script is the canonical build recipe for protected wheels.
"""
from __future__ import annotations

import subprocess
import sys
import sysconfig
from pathlib import Path

ENGINE_DIR = Path(__file__).parent / "trace" / "_engine"
NATIVE_SRC = ENGINE_DIR / "hamming_popcnt.c"


def _native_lib_name() -> str:
    return "_sricp_hamming.dll" if sys.platform == "win32" else "_sricp_hamming.so"


def build_native() -> Path:
    """Compile hamming_popcnt.c to a shared library (gcc/clang; MSVC on Windows)."""
    out = ENGINE_DIR / _native_lib_name()
    if sys.platform == "win32":
        # MSVC: cl /O2 /LD hamming_popcnt.c /Fe:_sricp_hamming.dll
        cmd = ["cl", "/O2", "/LD", str(NATIVE_SRC), f"/Fe:{out}"]
    else:
        cc = sysconfig.get_config_var("CC") or "cc"
        cmd = [cc, "-O3", "-funroll-loops", "-shared", "-fPIC", "-o", str(out), str(NATIVE_SRC)]
    print("[build_native]", " ".join(cmd))
    subprocess.run(cmd, check=True)
    return out


def build_cython() -> None:
    """Cythonize core.pyx -> core.{so,pyd}. Requires Cython (dev extra)."""
    try:
        from Cython.Build import cythonize  # noqa: F401
        from setuptools import Extension, setup
    except ImportError:
        print("[build_cython] Cython not installed; skipping (dev path uses ctypes).")
        return
    ext = Extension("trace._engine.core", [str(ENGINE_DIR / "core.pyx")])
    setup(
        name="trace-engine-core-ext",
        ext_modules=cythonize([ext], language_level="3"),
        script_args=["build_ext", "--inplace"],
    )


if __name__ == "__main__":
    build_native()
    build_cython()
    print("Done. Run tools/encrypt_blob.py to produce _engine_blob.bin for protected wheels.")
