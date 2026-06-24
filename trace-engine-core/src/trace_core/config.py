"""Runtime configuration for the SRICP API service."""
from __future__ import annotations

import os
from pathlib import Path

# Load .env from the project root (no-op if file absent or python-dotenv not installed)
_PROJECT_ROOT = Path(__file__).parent.parent.resolve()
try:
    from dotenv import load_dotenv
    load_dotenv(_PROJECT_ROOT / ".env", override=False)
except ImportError:
    pass
_DEFAULT_DATA = str(_PROJECT_ROOT / "data")
_DEFAULT_RESULTS = str(_PROJECT_ROOT / "results")

DATA_DIR = Path(os.environ.get("DATA_DIR", _DEFAULT_DATA))
GROUPS_DIR = DATA_DIR / "groups"
INDEX_PATH = DATA_DIR / "memory_index_u8.bin"
VECTORS_PATH = DATA_DIR / "memory_vectors_f32.npy"
METADATA_PATH = DATA_DIR / "memory_metadata.jsonl"
HNSW_PATH = DATA_DIR / "memory_hnsw.bin"
RESULTS_DIR = Path(os.environ.get("RESULTS_DIR", _DEFAULT_RESULTS))

DEFAULT_K = int(os.environ.get("DEFAULT_K", "10"))
AMBIGUITY_THRESHOLD = float(os.environ.get("AMBIGUITY_THRESHOLD", "0.15"))

# ── Signature width / modality profile ─────────────────────────────────────────
# 64-byte (512-bit) is the DEFAULT — the CLIP-visual / original SRICP width, and the
# lighter, faster path on bandwidth-bound hardware (measured ~1.46x faster scan than
# 96-byte on a Pi Zero 2 W, 2026-06-15). Set SIG_BITS=768 (or env TRACE_SIG_BITS=768)
# to switch to the 96-byte mpnet *text* width — which is also the frozen FPGA golden
# (hdl/ref/trace_ref.py, rtl/hamming768.v). The native kernel is width-agnostic: it
# takes `words` (= SIG_WORDS) at call time, so no rebuild is needed to switch.
SIG_BITS = int(os.environ.get("SIG_BITS", os.environ.get("TRACE_SIG_BITS", "512")))
if SIG_BITS not in (512, 768):
    raise ValueError(f"SIG_BITS must be 512 (64-byte, default) or 768 (96-byte), got {SIG_BITS}")
SIG_BYTES = SIG_BITS // 8           # 64 (default) or 96
SIG_WORDS = SIG_BYTES // 8          # 8 or 12 — the native kernel `words` argument
SIG_PROFILE = "visual_clip_512" if SIG_BITS == 512 else "text_mpnet_768"
