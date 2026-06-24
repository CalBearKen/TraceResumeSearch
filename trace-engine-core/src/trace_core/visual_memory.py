"""Visual SRICP memory — append-only binary index built from live camera frames.

Camera capture (OpenCV) runs in a background thread.
Browser ingestion comes through the /visual/ingest API endpoint.
One RLock serialises all index mutations.

Index format:    uint8[N, 64]   (64-byte SRICP signatures from CLIP 512-dim)
Thumbnails:      JPEG 160×120 saved to thumbnails_dir/{memory_id}.jpg
Persistence:     data_dir/index.bin (raw binary) + data_dir/metadata.jsonl
"""
from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)

_DEDUP_COSINE = 0.95   # skip frame if cosine sim to last ingested > this
_MAX_FRAMES   = 500_000

class VisualMemory:
    """Live-ingested SRICP index.  Thread-safe for concurrent ingestion + search."""

    def __init__(
        self,
        thumbnails_dir: Path,
        post_ingest_cb: Optional[Callable[[str], Any]] = None,
        data_dir: Optional[Path] = None,
        ttl_seconds: Optional[float] = None,
    ):
        self.thumbnails_dir = thumbnails_dir
        self.thumbnails_dir.mkdir(parents=True, exist_ok=True)

        self._ttl_seconds = ttl_seconds
        self._lock  = threading.RLock()
        self._index: Optional[np.ndarray] = None   # uint8[N, 64]
        self._meta:  List[Dict]           = []

        self._last_vec: Optional[np.ndarray] = None
        self._post_ingest_cb = post_ingest_cb

        # Persistence
        self._data_dir   = data_dir
        self._index_path = (data_dir / "index.bin")      if data_dir else None
        self._meta_path  = (data_dir / "metadata.jsonl") if data_dir else None
        self._vectors:  Optional[np.ndarray] = None   # float32[N, 512] for benchmarking
        self._vec_path  = (data_dir / "vectors.bin")   if data_dir else None

        if data_dir:
            data_dir.mkdir(parents=True, exist_ok=True)
            self._load_persistent()

        # Camera thread state
        self._cam_running = False
        self._cam_thread: Optional[threading.Thread] = None

        # Public counters (written from camera thread, read from API)
        self.frames_captured = 0
        self.frames_ingested = 0
        self.ingest_fps      = 0.0
        self.cam_error: Optional[str] = None

    # ── Properties ────────────────────────────────────────────────────────────

    @property
    def count(self) -> int:
        if self._ttl_seconds is None:
            return len(self._meta)
        now = time.time()
        return sum(1 for m in self._meta if now - m.get("timestamp", 0) <= self._ttl_seconds)

    @property
    def cam_running(self) -> bool:
        return self._cam_running

    # ── Persistence ───────────────────────────────────────────────────────────

    def _load_persistent(self) -> None:
        """Load index.bin + metadata.jsonl on startup, applying TTL filter."""
        if not self._meta_path or not self._index_path:
            return
        if not self._meta_path.exists() or not self._index_path.exists():
            return

        now = time.time()
        ttl = self._ttl_seconds

        meta_all: List[Dict] = []
        try:
            with open(self._meta_path, "r") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        meta_all.append(json.loads(line))
        except Exception as exc:
            logger.warning("Could not read metadata.jsonl: %s", exc)
            return

        try:
            raw = self._index_path.read_bytes()
        except Exception as exc:
            logger.warning("Could not read index.bin: %s", exc)
            return

        n_stored = len(raw) // 64
        n_meta   = len(meta_all)
        if n_stored != n_meta:
            logger.warning(
                "index.bin rows (%d) != metadata lines (%d); truncating to min",
                n_stored, n_meta,
            )
            n        = min(n_stored, n_meta)
            meta_all = meta_all[:n]
            raw      = raw[:n * 64]
            n_stored = n

        if n_stored == 0:
            return

        sigs = np.frombuffer(raw, dtype=np.uint8).reshape(n_stored, 64)
        keep = [i for i, m in enumerate(meta_all)
                if ttl is None or now - m.get("timestamp", 0) <= ttl]

        if not keep:
            logger.info("Persistent index: all %d rows expired", n_stored)
            return

        with self._lock:
            self._meta  = [meta_all[i] for i in keep]
            self._index = sigs[keep].copy()
            self.frames_ingested = len(self._meta)

        expired = n_stored - len(keep)
        logger.info(
            "Loaded %d frames from persistent index%s",
            len(keep),
            f" ({expired} expired)" if expired else "",
        )

        if self._vec_path and self._vec_path.exists():
            try:
                raw_vecs = self._vec_path.read_bytes()
                n_vecs   = len(raw_vecs) // (512 * 4)
                if n_vecs == n_stored:
                    vecs_all = np.frombuffer(raw_vecs, dtype=np.float32).reshape(n_stored, 512)
                    with self._lock:
                        self._vectors = vecs_all[keep].copy()
            except Exception as exc:
                logger.warning("Could not load vectors.bin: %s", exc)

    def set_ttl(self, ttl_seconds: Optional[float]) -> None:
        self._ttl_seconds = ttl_seconds

    def clear(self) -> int:
        """Delete all frames (memory + disk). Returns the number of frames removed."""
        import shutil as _shutil
        with self._lock:
            count = len(self._meta)
            self._index = None
            self._meta  = []
            self._last_vec = None
            self.frames_ingested = 0
            for p in (self._index_path, self._meta_path, self._vec_path):
                if p and p.exists():
                    p.unlink()
        if self.thumbnails_dir.exists():
            _shutil.rmtree(self.thumbnails_dir)
        self.thumbnails_dir.mkdir(parents=True, exist_ok=True)
        return count

    # ── Single-frame ingestion ────────────────────────────────────────────────

    def ingest(
        self,
        vec: np.ndarray,       # float32[512], L2-normalised
        sig: np.ndarray,       # uint8[64]
        source: str = "camera",
        label: str = "",
        video_time_s: Optional[float] = None,
        video_filename: Optional[str] = None,
    ) -> Optional[str]:
        """Append one frame.  Returns memory_id or None if deduplicated."""
        if _is_duplicate(vec, self._last_vec, _DEDUP_COSINE):
            return None
        self._last_vec = vec

        memory_id = str(uuid.uuid4())
        record = {
            "memory_id":      memory_id,
            "timestamp":      time.time(),
            "thumb":          str(self.thumbnails_dir / f"{memory_id}.jpg"),
            "source":         source,
            "label":          label,
            "video_time_s":   video_time_s,
            "video_filename": video_filename,
        }

        with self._lock:
            if self._index is None:
                self._index = sig[None, :].copy()
            else:
                self._index = np.vstack([self._index, sig[None, :]])
            if self._vectors is None:
                self._vectors = vec[None, :].copy()
            else:
                self._vectors = np.vstack([self._vectors, vec[None, :]])
            self._meta.append(record)
            # Append to disk files (fail-safe: log warning, don't raise)
            if self._index_path and self._meta_path:
                try:
                    with open(self._index_path, "ab") as f:
                        f.write(sig.astype(np.uint8).tobytes())
                    with open(self._meta_path, "a") as f:
                        f.write(json.dumps(record) + "\n")
                except Exception as exc:
                    logger.warning("Persistence write error: %s", exc)
            if self._vec_path:
                try:
                    with open(self._vec_path, "ab") as f:
                        f.write(vec.astype(np.float32).tobytes())
                except Exception as exc:
                    logger.warning("Vector persistence write error: %s", exc)

        self.frames_ingested += 1
        if self._post_ingest_cb:
            self._post_ingest_cb(memory_id)

        return memory_id

    def save_thumbnail(self, image, memory_id: str) -> None:
        try:
            from PIL import Image as PilImg
            path  = self.thumbnails_dir / f"{memory_id}.jpg"
            thumb = image.resize((160, 120), PilImg.LANCZOS)
            thumb.save(path, "JPEG", quality=75)
        except Exception as exc:
            logger.debug("Thumbnail save: %s", exc)

    def thumbnail_path(self, memory_id: str) -> Path:
        return self.thumbnails_dir / f"{memory_id}.jpg"

    # ── Hamming search ────────────────────────────────────────────────────────

    def search(self, query_sig: np.ndarray, k: int = 5) -> Tuple[List[Dict], float]:
        """Returns (results, latency_ms). Expired entries (TTL) are excluded."""
        from .clip_encoder import visual_hamming_batch
        now = time.time()
        ttl = self._ttl_seconds

        with self._lock:
            if self._index is None or not self._meta:
                return [], 0.0
            idx_snap  = self._index.copy()
            meta_snap = list(self._meta)

        # Filter expired entries when TTL is active
        if ttl is not None:
            live = [(i, m) for i, m in enumerate(meta_snap)
                    if now - m.get("timestamp", 0) <= ttl]
            if not live:
                return [], 0.0
            live_idx, meta_snap = zip(*live)
            idx_snap  = idx_snap[list(live_idx)]
            meta_snap = list(meta_snap)

        t0    = time.perf_counter()
        dists = visual_hamming_batch(idx_snap, query_sig)
        n     = len(dists)
        top_k = min(k, n)
        order = np.argpartition(dists, top_k - 1)[:top_k]
        order = order[np.argsort(dists[order])]
        ms    = (time.perf_counter() - t0) * 1000.0

        MAX_BITS = query_sig.shape[0] * 8  # 512 for 64-byte sigs
        results  = []
        for rank, i in enumerate(order):
            m = meta_snap[int(i)]
            h = int(dists[i])
            results.append({
                "rank":           rank + 1,
                "memory_id":      m["memory_id"],
                "hamming":        h,
                "pct_diff":       round(h / MAX_BITS * 100, 1),
                "timestamp":      m["timestamp"],
                "label":          m.get("label", ""),
                "source":         m.get("source", "camera"),
                "video_time_s":   m.get("video_time_s"),
                "video_filename": m.get("video_filename"),
            })
        return results, ms

    def benchmark_data(self) -> Optional[tuple]:
        """Return (sigs: uint8[N,64], vecs: float32[N,512]) snapshot for benchmarking."""
        with self._lock:
            if self._index is None or self._vectors is None:
                return None
            n = len(self._meta)
            if len(self._index) != n or len(self._vectors) != n:
                return None
            return self._index[:n].copy(), self._vectors[:n].copy()

    # ── Recent feed ───────────────────────────────────────────────────────────

    def recent(self, n: int = 30) -> List[Dict]:
        with self._lock:
            meta = list(self._meta)
        ttl = self._ttl_seconds
        if ttl is not None:
            now  = time.time()
            meta = [m for m in meta if now - m.get("timestamp", 0) <= ttl]
        return list(reversed(meta[-n:]))

    # ── Status ────────────────────────────────────────────────────────────────

    def status(self) -> Dict:
        return {
            "cam_running":      self._cam_running,
            "frames_captured":  self.frames_captured,
            "frames_ingested":  self.frames_ingested,
            "ingest_fps":       self.ingest_fps,
            "index_size":       self.count,
            "index_bytes":      self.count * 64,
            "cam_error":        self.cam_error,
        }

    # ── Server-side camera capture (optional — browser ingestion is primary) ──

    def start_camera(
        self,
        encode_fn: Callable,
        quantize_fn: Callable,
        camera_index: int = 0,
        fps: float = 2.0,
    ) -> None:
        if self._cam_running:
            return
        self._cam_running = True
        self.cam_error    = None
        self._cam_thread  = threading.Thread(
            target=self._camera_loop,
            args=(encode_fn, quantize_fn, camera_index, fps),
            daemon=True,
        )
        self._cam_thread.start()
        logger.info("Server camera started (index=%d, %.1f fps)", camera_index, fps)

    def stop_camera(self) -> None:
        self._cam_running = False
        if self._cam_thread:
            self._cam_thread.join(timeout=4.0)
        logger.info("Server camera stopped. ingested=%d", self.frames_ingested)

    def _camera_loop(self, encode_fn, quantize_fn, camera_index, fps):
        try:
            import cv2
            from PIL import Image
        except ImportError:
            self.cam_error    = "opencv-python and Pillow required"
            self._cam_running = False
            return

        cap = cv2.VideoCapture(camera_index)
        if not cap.isOpened():
            self.cam_error    = f"Cannot open camera {camera_index}"
            self._cam_running = False
            return

        interval   = 1.0 / fps
        fp_window: List[float] = []

        while self._cam_running:
            t0     = time.perf_counter()
            ret, f = cap.read()
            if not ret:
                time.sleep(0.05)
                continue
            self.frames_captured += 1

            try:
                image = Image.fromarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
                vec   = encode_fn(image)
                sig   = quantize_fn(vec)
                mid   = self.ingest(vec, sig, source="server_cam")
                if mid:
                    self.save_thumbnail(image, mid)
            except Exception as exc:
                logger.warning("Camera encode error: %s", exc)

            elapsed = time.perf_counter() - t0
            fp_window.append(elapsed)
            if len(fp_window) > 8:
                fp_window.pop(0)
            self.ingest_fps = round(1.0 / (sum(fp_window) / len(fp_window)), 2)
            time.sleep(max(0.0, interval - elapsed))

        cap.release()


# ── Module helpers ────────────────────────────────────────────────────────────

def _is_duplicate(vec: np.ndarray, last: Optional[np.ndarray], threshold: float) -> bool:
    if last is None:
        return False
    return float(np.dot(vec, last)) > threshold
