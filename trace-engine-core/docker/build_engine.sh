#!/usr/bin/env bash
# Build the protected TRACE engine artifacts inside a Linux container, then run the
# suite in protected mode. Run from the repo root (bind-mounted at /work):
#   docker run --rm -v "F:/trace-engine-core:/work" -w /work trace-build bash docker/build_engine.sh
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH="$PWD:$PWD/src"

echo "== [1/4] native Hamming kernel =="
gcc -O3 -funroll-loops -shared -fPIC \
    -o trace/_engine/_sricp_hamming.so trace/_engine/hamming_popcnt.c
ls -l trace/_engine/_sricp_hamming.so

echo "== [2/4] cythonize core.pyx -> core.so (compiled wrapper; toolchain proof) =="
python - <<'PY'
from setuptools import Extension, setup
from Cython.Build import cythonize
setup(
    name="trace-engine-core-ext",
    ext_modules=cythonize(
        [Extension("trace._engine.core", ["trace/_engine/core.pyx"])],
        language_level="3",
    ),
    script_args=["build_ext", "--inplace"],
)
PY
ls -l trace/_engine/core*.so

echo "== [3/4] encrypt the native kernel -> _engine_blob.bin, drop the plaintext kernel =="
# The protected artifact is the native Hamming kernel: encrypt it, then remove the
# plaintext .so so protected mode MUST decrypt the blob to run (the on-disk fallback
# is gone). The compiled Cython wrapper + .c are build intermediates, not shipped here.
python tools/encrypt_blob.py trace/_engine/_sricp_hamming.so --out trace/_engine/_engine_blob.bin
rm -f trace/_engine/_sricp_hamming.so trace/_engine/core*.so trace/_engine/core*.c
ls -l trace/_engine/_engine_blob.bin

echo "== [4/4] tests (protected mode on) =="
TRACE_PROTECTED=1 python -m pytest -q

echo
echo "Artifact in trace/_engine/:  _engine_blob.bin (AES-256-GCM encrypted native kernel)."
echo "The plaintext kernel was removed; protected mode decrypts the blob in memory to run."
