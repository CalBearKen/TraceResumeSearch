"""Build-time blob encryptor (Phase 7).

Encrypts the compiled engine extension (or, for a dev demo, any binary such as the
prebuilt native lib) with AES-256-GCM into _engine_blob.bin. Only the blob + native
lib ship in protected wheels; the plaintext extension is never distributed.

Usage:
    python tools/encrypt_blob.py <input> [--out trace/_engine/_engine_blob.bin]
                                         [--key-hex <64 hex chars>]

With no --key-hex the key is derived from this machine's fingerprint (dev). For real
wheels the build supplies the split key; the server half is added at license check-in.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(_ROOT), str(_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from trace._engine import crypto, keyprovider  # noqa: E402

DEFAULT_OUT = Path("trace/_engine/_engine_blob.bin")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="AES-256-GCM encrypt the engine into a blob")
    ap.add_argument("input", help="path to the compiled extension / binary to protect")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="output blob path")
    ap.add_argument("--key-hex", default=None, help="32-byte AES key as 64 hex chars")
    args = ap.parse_args(argv)

    key = bytes.fromhex(args.key_hex) if args.key_hex else keyprovider.derive_key()
    out = crypto.encrypt_file(args.input, args.out, key)
    src = Path(args.input)
    print(f"encrypted {src} ({src.stat().st_size} B) -> {out} ({out.stat().st_size} B)")
    if not args.key_hex:
        print("NOTE: key derived from this machine's fingerprint (dev). "
              "Protected wheels must use the split build key.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
