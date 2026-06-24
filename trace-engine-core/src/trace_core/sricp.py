"""Pure-numpy SRICP search primitives for edge deployment.

No PyTorch, no transformers — only numpy and the stdlib.
Compatible with index.bin files produced by the SRICP web app and ingest.py.

Index format: flat binary uint8[N * 64] — same as visual_memory.py.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import List, NamedTuple, Optional, Tuple

import numpy as np


# Default signature width comes from config: 64-byte/512-bit by default; set
# SIG_BITS=768 in the env for the 96-byte/768-bit FPGA-golden text width. The
# compute kernels below are width-agnostic (they derive `words` from the array
# shape), so these constants only set the default for index parsing + confidence.
# Falls back to 64/512 if config isn't importable (sricp.py used standalone).
try:
    from .config import SIG_BYTES, SIG_BITS
except Exception:
    SIG_BYTES = 64    # 512 bits packed into 64 bytes
    SIG_BITS  = 512   # total bits per signature


class Match(NamedTuple):
    rank:           int
    index:          int        # position in the loaded index
    hamming:        int        # raw Hamming distance (0 = identical, 512 = opposite)
    confidence:     float      # 0.0–1.0; 1.0 = perfect match
    label:          str
    memory_id:      str
    source:         str
    thumbnail:      Optional[str]   # path to .jpg or None


def quantize(vec: np.ndarray) -> np.ndarray:
    """float32[D] → uint8[D/8] sign-bit packed (little-endian bit order)."""
    if vec.dtype != np.float32:
        vec = vec.astype(np.float32)
    bits = (vec > 0).astype(np.uint8)
    return np.packbits(bits, bitorder="little")


# Native POPCNT kernel (hamming_popcnt.c → _sricp_hamming.so, built per-arch).
# The numpy fallback expands every byte 8× via unpackbits — on bandwidth-starved
# ARM that costs ~10× the native path, so the .so matters most on the device.
_native_lib = None
_native_tried = False


def _native_hamming():
    global _native_lib, _native_tried
    if not _native_tried:
        _native_tried = True
        import ctypes
        for name in ("_sricp_hamming.so", "_sricp_hamming.dll"):
            so = Path(__file__).with_name(name)
            if so.exists():
                try:
                    lib = ctypes.CDLL(str(so))
                    lib.hamming_batch.argtypes = [
                        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                        ctypes.c_int, ctypes.c_int]
                    lib.hamming_batch.restype = None
                    _native_lib = lib
                    break
                except OSError:
                    pass
    return _native_lib


def hamming_batch(index: np.ndarray, query: np.ndarray) -> np.ndarray:
    """XOR + popcount over uint8[N, SIG_BYTES] index.  Returns int32[N]."""
    lib = _native_hamming()
    if lib is not None and index.ndim == 2 and index.shape[1] % 8 == 0 and len(index):
        idx = np.ascontiguousarray(index)
        q = np.ascontiguousarray(query, dtype=np.uint8)
        out = np.empty(idx.shape[0], dtype=np.int32)
        lib.hamming_batch(idx.ctypes.data, q.ctypes.data, out.ctypes.data,
                          int(idx.shape[0]), int(idx.shape[1] // 8))
        return out
    xor = np.bitwise_xor(index, query[None, :])
    return np.unpackbits(xor, axis=1, bitorder="little").sum(axis=1).astype(np.int32)


def distance_to_confidence(hamming: int, sig_bits: int = SIG_BITS) -> float:
    """Map Hamming distance → confidence score [0, 1].

    d=0   → 1.0 (perfect match)
    d=256 → 0.0 (random; expected for unrelated vectors)
    d>256 → negative, clamped to 0
    """
    return float(max(0.0, (sig_bits / 2 - hamming) / (sig_bits / 2)))


def search(
    index: np.ndarray,
    meta:  List[dict],
    query: np.ndarray,
    k:     int = 5,
) -> List[Match]:
    """Search uint8[N, 64] index, return top-k Match objects sorted by distance."""
    if len(index) == 0:
        return []
    dists  = hamming_batch(index, query)
    n      = len(dists)
    top_k  = min(k, n)
    order  = np.argpartition(dists, top_k - 1)[:top_k]
    order  = order[np.argsort(dists[order])]

    results = []
    for rank, i in enumerate(order):
        m   = meta[int(i)]
        h   = int(dists[i])
        results.append(Match(
            rank=rank + 1,
            index=int(i),
            hamming=h,
            confidence=distance_to_confidence(h),
            label=m.get("label", ""),
            memory_id=m.get("memory_id", ""),
            source=m.get("source", ""),
            thumbnail=m.get("thumb"),
        ))
    return results


# ── File I/O ──────────────────────────────────────────────────────────────────

def load_index(path: str | Path) -> np.ndarray:
    """Load uint8[N, 64] index from binary file."""
    raw = Path(path).read_bytes()
    n   = len(raw) // SIG_BYTES
    if n == 0:
        return np.zeros((0, SIG_BYTES), dtype=np.uint8)
    return np.frombuffer(raw, dtype=np.uint8).reshape(n, SIG_BYTES).copy()


def load_metadata(path: str | Path) -> List[dict]:
    """Load metadata from JSON-Lines file."""
    records = []
    with open(path, "r") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def save_index(index: np.ndarray, path: str | Path) -> None:
    Path(path).write_bytes(index.astype(np.uint8).tobytes())


def append_index(sig: np.ndarray, path: str | Path) -> None:
    with open(path, "ab") as f:
        f.write(sig.astype(np.uint8).tobytes())


def append_metadata(record: dict, path: str | Path) -> None:
    with open(path, "a") as f:
        f.write(json.dumps(record) + "\n")


# ── Row-aligned memory_id sidecar + integrity ──────────────────────────────────
#
# `index.bin` rows carry no identity, so the only thing linking signature row i to
# its metadata is positional alignment with line i of `metadata.jsonl`. A single
# non-atomic append, partial write, or stray blank line silently shifts every
# subsequent row, which is what makes the assistant play the wrong video.
#
# The sidecar stores one memory_id per index row (JSON-encoded string per line),
# so alignment can be reconciled by joining on memory_id instead of position.

def ids_path_for(index_path: str | Path) -> Path:
    """Derive the row-aligned id sidecar path from an index path.

    index.bin -> index_ids.jsonl ; chat_index.bin -> chat_index_ids.jsonl
    """
    p = Path(index_path)
    return p.with_name(f"{p.stem}_ids.jsonl")


def load_ids(path: str | Path) -> List[str]:
    """Load the memory_id sidecar (one JSON string per line)."""
    p = Path(path)
    if not p.exists():
        return []
    ids: List[str] = []
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                ids.append(str(json.loads(line)))
            except Exception:
                ids.append(line)
    return ids


def save_ids(ids: List[str], path: str | Path) -> None:
    text = "".join(json.dumps(str(i)) + "\n" for i in ids)
    Path(path).write_text(text, encoding="utf-8")


def _fsync_append(path: Path, write_fn) -> None:
    with open(path, "ab") as f:
        write_fn(f)
        f.flush()
        os.fsync(f.fileno())


def append_entry(
    sig:        np.ndarray,
    record:     dict,
    index_path: str | Path,
    meta_path:  str | Path,
    ids_path:   Optional[str | Path] = None,
) -> None:
    """Atomic, row-aligned append of one signature + metadata + id sidecar.

    Writes metadata, then the id sidecar, then the index, fsync-ing each so that a
    crash leaves at most a trailing imbalance that `realign` truncates safely.
    Replaces separate append_index/append_metadata calls so the three files stay
    in lockstep.
    """
    index_path = Path(index_path)
    meta_path  = Path(meta_path)
    ids_path   = Path(ids_path) if ids_path else ids_path_for(index_path)
    memory_id  = str(record.get("memory_id", ""))

    _fsync_append(meta_path, lambda f: f.write((json.dumps(record) + "\n").encode("utf-8")))
    _fsync_append(ids_path,  lambda f: f.write((json.dumps(memory_id) + "\n").encode("utf-8")))
    _fsync_append(index_path, lambda f: f.write(sig.astype(np.uint8).tobytes()))


def append_batch(
    sigs:       np.ndarray,
    records:    List[dict],
    index_path: str | Path,
    meta_path:  str | Path,
    ids_path:   Optional[str | Path] = None,
) -> None:
    """Atomic, row-aligned batch append of signatures + metadata + id sidecar.
    """
    index_path = Path(index_path)
    meta_path  = Path(meta_path)
    ids_path   = Path(ids_path) if ids_path else ids_path_for(index_path)

    meta_payload = "".join(json.dumps(r) + "\n" for r in records).encode("utf-8")
    ids_payload  = "".join(json.dumps(str(r.get("memory_id", ""))) + "\n" for r in records).encode("utf-8")
    sigs_payload = sigs.astype(np.uint8).tobytes()

    _fsync_append(meta_path, lambda f: f.write(meta_payload))
    _fsync_append(ids_path,  lambda f: f.write(ids_payload))
    _fsync_append(index_path, lambda f: f.write(sigs_payload))


def _count_jsonl(path: Path) -> Tuple[List[dict], int]:
    """Return (valid_records, bad_or_blank_line_count)."""
    records: List[dict] = []
    bad = 0
    if not path.exists():
        return records, bad
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s:
                bad += 1
                continue
            try:
                records.append(json.loads(s))
            except Exception:
                bad += 1
    return records, bad


def diagnose(
    index_path: str | Path,
    meta_path:  str | Path,
    ids_path:   Optional[str | Path] = None,
) -> dict:
    """Inspect index/metadata/sidecar alignment without modifying anything."""
    index_path = Path(index_path)
    meta_path  = Path(meta_path)
    ids_path   = Path(ids_path) if ids_path else ids_path_for(index_path)

    raw_len     = index_path.stat().st_size if index_path.exists() else 0
    index_rows  = raw_len // SIG_BYTES
    partial     = raw_len % SIG_BYTES
    records, bad_lines = _count_jsonl(meta_path)
    meta_rows   = len(records)
    ids         = load_ids(ids_path)
    id_rows     = len(ids)
    has_sidecar = ids_path.exists()

    mem_ids       = [r.get("memory_id", "") for r in records]
    missing_ids   = sum(1 for m in mem_ids if not m)
    seen, dupes   = set(), 0
    for m in mem_ids:
        if m and m in seen:
            dupes += 1
        seen.add(m)

    # Positional order check: even when counts match, the sidecar can reveal that
    # metadata line i no longer describes index row i (the wrong-video case).
    order_mismatch = 0
    if has_sidecar and id_rows == meta_rows:
        for i in range(meta_rows):
            if ids[i] != mem_ids[i]:
                order_mismatch += 1

    issues: List[str] = []
    if partial:
        issues.append(f"index.bin has {partial} trailing bytes (not a whole {SIG_BYTES}-byte row)")
    if index_rows != meta_rows:
        issues.append(f"index rows ({index_rows}) != metadata records ({meta_rows})")
    if has_sidecar and id_rows != index_rows:
        issues.append(f"id sidecar rows ({id_rows}) != index rows ({index_rows})")
    if order_mismatch:
        issues.append(f"{order_mismatch} row(s) where metadata order != index order")
    if bad_lines:
        issues.append(f"{bad_lines} blank/unparseable metadata line(s)")
    if missing_ids:
        issues.append(f"{missing_ids} metadata record(s) missing memory_id")
    if dupes:
        issues.append(f"{dupes} duplicate memory_id(s)")
    if not has_sidecar:
        issues.append("no id sidecar yet (run realign to build one for exact future repair)")

    aligned = (partial == 0 and index_rows == meta_rows and bad_lines == 0
               and order_mismatch == 0
               and (not has_sidecar or id_rows == index_rows))

    return {
        "aligned":         aligned,
        "index_rows":      index_rows,
        "metadata_rows":   meta_rows,
        "id_rows":         id_rows,
        "has_sidecar":     has_sidecar,
        "partial_bytes":   partial,
        "blank_or_bad":    bad_lines,
        "missing_ids":     missing_ids,
        "duplicate_ids":   dupes,
        "order_mismatch":  order_mismatch,
        "issues":          issues,
    }


def realign(
    index_path: str | Path,
    meta_path:  str | Path,
    ids_path:   Optional[str | Path] = None,
    backup:     bool = True,
) -> dict:
    """Repair index/metadata/sidecar alignment.

    Exact mode (sidecar present): rebuild metadata order to match index rows by
    joining on memory_id, dropping rows that lack a counterpart on either side.
    Safe mode (no usable sidecar): truncate to the common length and build the
    sidecar from the surviving metadata so future repairs can be exact.
    """
    index_path = Path(index_path)
    meta_path  = Path(meta_path)
    ids_path   = Path(ids_path) if ids_path else ids_path_for(index_path)

    before = diagnose(index_path, meta_path, ids_path)

    index = load_index(index_path)
    records, _ = _count_jsonl(meta_path)
    ids = load_ids(ids_path)
    index_rows = len(index)

    if backup:
        for p in (index_path, meta_path, ids_path):
            if p.exists():
                Path(str(p) + ".bak").write_bytes(p.read_bytes())

    exact = ids_path.exists() and len(ids) >= index_rows and index_rows > 0
    if exact:
        meta_by_id = {r.get("memory_id", ""): r for r in records if r.get("memory_id")}
        kept_rows, new_meta, new_ids = [], [], []
        for i in range(index_rows):
            mid = ids[i] if i < len(ids) else ""
            rec = meta_by_id.get(mid)
            if mid and rec is not None:
                kept_rows.append(i)
                new_meta.append(rec)
                new_ids.append(mid)
        new_index = index[np.array(kept_rows)] if kept_rows else np.zeros((0, SIG_BYTES), dtype=np.uint8)
        mode = "exact"
    else:
        n = min(index_rows, len(records))
        new_index = index[:n]
        new_meta  = records[:n]
        new_ids   = [r.get("memory_id", "") for r in new_meta]
        mode = "safe_truncate"

    save_index(new_index, index_path)
    meta_path.write_text(
        "".join(json.dumps(m) + "\n" for m in new_meta), encoding="utf-8")
    save_ids(new_ids, ids_path)

    after = diagnose(index_path, meta_path, ids_path)
    return {
        "mode":            mode,
        "rows_before":     before["index_rows"],
        "rows_after":      after["index_rows"],
        "dropped":         before["index_rows"] - after["index_rows"],
        "backup":          backup,
        "before":          before,
        "after":           after,
    }
