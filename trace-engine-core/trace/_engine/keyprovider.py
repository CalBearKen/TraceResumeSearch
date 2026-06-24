"""Engine-key reconstruction (split key, Phase 7).

AES engine key = HKDF(machine_half XOR server_half)  (TRACE_Technical_Design.md §4.3).
- machine_half: derived locally from the machine fingerprint (CPU + primary MAC).
- server_half: returned by the license check-in (Phase 6). Revoking a license stops the
  server returning a valid half, so the blob can no longer be decrypted after grace.

Dev mode (no license backend, Phase 6 paused): server_half is None and the key is derived
from the machine half alone — enough to exercise the full encrypt/decrypt/load pipeline.
The license subsystem will inject the server half via set_server_half() / get_server_half().
"""
from __future__ import annotations

import hashlib
import platform
import uuid
from typing import Callable, Optional

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_HKDF_SALT = b"trace-sdk-engine-v1"
_HKDF_INFO = b"aes-256-gcm-engine-blob"

# Phase 6 sets this to a callable returning the server key-half (32 bytes) or None.
_server_half_provider: Optional[Callable[[], Optional[bytes]]] = None


def machine_half() -> bytes:
    """32-byte machine-bound secret from CPU string + primary MAC (sha256)."""
    raw = (platform.processor() + "|" + str(uuid.getnode())).encode("utf-8")
    return hashlib.sha256(raw).digest()


def set_server_half_provider(fn: Optional[Callable[[], Optional[bytes]]]) -> None:
    """License subsystem hook (Phase 6) to supply the server key-half."""
    global _server_half_provider
    _server_half_provider = fn


def _server_half() -> Optional[bytes]:
    if _server_half_provider is None:
        return None
    half = _server_half_provider()
    return half if half else None


def derive_key(server_half: Optional[bytes] = None) -> bytes:
    """Reconstruct the 32-byte AES engine key.

    server_half overrides the registered provider when given; otherwise the provider
    (Phase 6) is consulted; otherwise the machine half alone is used (dev).
    """
    mh = machine_half()
    sh = server_half if server_half is not None else _server_half()
    if sh:
        sh = sh.ljust(32, b"\x00")[:32]
        ikm = bytes(a ^ b for a, b in zip(mh, sh))
    else:
        ikm = mh
    return HKDF(algorithm=hashes.SHA256(), length=32,
                salt=_HKDF_SALT, info=_HKDF_INFO).derive(ikm)
