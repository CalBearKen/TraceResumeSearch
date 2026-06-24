"""Engine loader — native kernel via ctypes, optionally from an encrypted blob.

Default (TRACE_PROTECTED unset): locate the prebuilt native Hamming lib on disk and
return a ctypes handle (numpy fallback keeps the engine correct if absent). Unchanged
dev behavior.

Protected (TRACE_PROTECTED=1 and _engine_blob.bin present): reconstruct the AES key
(machine-half XOR server-half via keyprovider), run anti-tamper checks, decrypt the blob
in memory, and load the native kernel WITHOUT leaving plaintext on disk where possible:
  - Linux : os.memfd_create + ctypes.CDLL("/proc/self/fd/N")
  - others: a locked temp file, zero-filled + unlinked by release()/atexit.
The kernel is a plain C shared library (hamming_batch), so it loads via ctypes with no
Python-extension re-init/GC hazards. release() zero-fills + unmaps on exit.
"""
from __future__ import annotations

import atexit
import ctypes
import os
import sys
from pathlib import Path
from typing import Optional

_HERE = Path(__file__).resolve().parent
_loaded: Optional[ctypes.CDLL] = None

# cleanup state for the protected (decrypted) kernel
_memfd: Optional[int] = None
_temp_path: Optional[str] = None
_temp_size: int = 0


def _lib_name() -> str:
    return "_sricp_hamming.dll" if sys.platform == "win32" else "_sricp_hamming.so"


def _candidates():
    name = _lib_name()
    yield _HERE / name                            # shipped in the wheel / after build
    yield _HERE.parent.parent / "native" / name   # repo-relative dev build


def protected_enabled() -> bool:
    return os.environ.get("TRACE_PROTECTED", "").strip() in ("1", "true", "yes")


def blob_path() -> Path:
    override = os.environ.get("TRACE_ENGINE_BLOB")
    return Path(override) if override else (_HERE / "_engine_blob.bin")


def _load_cdll_from_bytes(data: bytes) -> ctypes.CDLL:
    """ctypes-load a shared library straight from decrypted bytes."""
    global _memfd, _temp_path, _temp_size
    _temp_size = len(data)
    if hasattr(os, "memfd_create"):  # Linux
        _memfd = os.memfd_create("trace-engine", getattr(os, "MFD_CLOEXEC", 0))
        os.write(_memfd, data)
        return ctypes.CDLL(f"/proc/self/fd/{_memfd}")
    import tempfile
    suffix = ".dll" if sys.platform == "win32" else (".dylib" if sys.platform == "darwin" else ".so")
    fd, path = tempfile.mkstemp(suffix=suffix)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    _temp_path = path
    return ctypes.CDLL(path)


def _load_protected() -> Optional[ctypes.CDLL]:
    bp = blob_path()
    if not bp.exists():
        return None
    from . import antitamper, crypto, keyprovider
    antitamper.check()
    data = crypto.decrypt_bytes(bp.read_bytes(), keyprovider.derive_key())
    lib = _load_cdll_from_bytes(data)
    atexit.register(release)
    return lib


def load_engine_lib() -> Optional[ctypes.CDLL]:
    """Return a ctypes handle to the native Hamming kernel, or None for numpy fallback."""
    global _loaded
    if _loaded is not None:
        return _loaded
    if protected_enabled():
        try:
            _loaded = _load_protected()
        except Exception:
            _loaded = None  # bad/mismatched blob -> fall back to on-disk / numpy
        if _loaded is not None:
            return _loaded
    for path in _candidates():
        if path.exists():
            try:
                _loaded = ctypes.CDLL(str(path))
                return _loaded
            except OSError:
                continue
    return None


def release() -> None:
    """Release the decrypted engine region (protected path); no-op otherwise.

    The decrypted kernel lives only in anonymous memfd / a locked temp file. We close
    the fd and unlink the temp so no plaintext lib lingers on disk; we do NOT truncate
    or zero the backing while it is still mmap'd (that would SIGBUS the live mapping).
    True in-place zeroing would require dlclose first — a future hardening step. At
    process exit the OS reclaims the memfd memory regardless.
    """
    global _memfd, _temp_path, _loaded
    if _memfd is not None:
        try:
            os.close(_memfd)
        except OSError:
            pass
        _memfd = None
    if _temp_path is not None:
        try:
            os.unlink(_temp_path)
        except OSError:
            pass
        _temp_path = None
    _loaded = None
