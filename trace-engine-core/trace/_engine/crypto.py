"""AES-256-GCM blob encryption helpers (engine protection pipeline, Phase 7).

Blob layout: nonce(12) || ciphertext || tag(16)  (AESGCM appends the tag).
Build-time `tools/encrypt_blob.py` encrypts the compiled extension to _engine_blob.bin;
runtime `loader.py` decrypts it in memory with the reconstructed key.
"""
from __future__ import annotations

import os
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_BYTES = 12


def encrypt_bytes(data: bytes, key: bytes) -> bytes:
    if len(key) != 32:
        raise ValueError("AES-256 key must be 32 bytes")
    nonce = os.urandom(NONCE_BYTES)
    return nonce + AESGCM(key).encrypt(nonce, data, None)


def decrypt_bytes(blob: bytes, key: bytes) -> bytes:
    if len(key) != 32:
        raise ValueError("AES-256 key must be 32 bytes")
    if len(blob) <= NONCE_BYTES:
        raise ValueError("blob too short")
    nonce, ct = blob[:NONCE_BYTES], blob[NONCE_BYTES:]
    return AESGCM(key).decrypt(nonce, ct, None)


def encrypt_file(in_path, out_path, key: bytes) -> Path:
    data = Path(in_path).read_bytes()
    out = Path(out_path)
    out.write_bytes(encrypt_bytes(data, key))
    return out
