"""Central timeline index — maps (timestamp, store, record_id) for every SRICP memory.

Design
------
Every store writes a row here at insert time via register().  Timeline tools
read directly from this table — no file-scanning, no periodic sync, always
current.

A one-time reconcile_from_jsonl() is called at startup to populate the table
from any records written before this module was in use (backward compat).
After that, all new writes register() immediately so the table is always live.

Schema
------
timeline
  record_id     TEXT PK   — UUID / memory_id (unique across all stores)
  ts            REAL       — Unix epoch, the alignment key
  store         TEXT       — visual | video | notes | chat | profile_text | profile_fact
  label         TEXT       — object label or role for quick display
  preview       TEXT       — short text snippet (note, chat turn, profile text)
  video_file    TEXT       — original video filename (video store only)
  video_time_s  REAL       — position within video (video store only)
  thumb         TEXT       — relative path to thumbnail (visual store only)
"""
from __future__ import annotations

import json
import logging
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

_SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS timeline (
    record_id    TEXT PRIMARY KEY,
    ts           REAL NOT NULL DEFAULT 0,
    store        TEXT NOT NULL,
    label        TEXT,
    preview      TEXT,
    video_file   TEXT,
    video_time_s REAL,
    thumb        TEXT
);
CREATE INDEX IF NOT EXISTS idx_tl_ts    ON timeline(ts);
CREATE INDEX IF NOT EXISTS idx_tl_store ON timeline(store);
CREATE INDEX IF NOT EXISTS idx_tl_ts_st ON timeline(ts, store);
"""


class MemoryRegistry:
    """Central write-time timeline index backed by SQLite."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self._init_db()

    # ── schema ────────────────────────────────────────────────────────────────

    def _init_db(self) -> None:
        with self._conn() as conn:
            for stmt in _SCHEMA.strip().split(";"):
                s = stmt.strip()
                if s:
                    conn.execute(s)

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    # ── write ─────────────────────────────────────────────────────────────────

    def register(
        self,
        *,
        record_id:    Optional[str]   = None,
        ts:           Optional[float]  = None,
        store:        Optional[str]   = None,
        label:        Optional[str]   = None,
        preview:      Optional[str]   = None,
        video_file:   Optional[str]   = None,
        video_time_s: Optional[float] = None,
        thumb:        Optional[str]   = None,
        # ── Legacy kwarg aliases (old MemoryRegistry API) ──────────────────
        id:           Optional[str]   = None,   # → record_id
        timestamp:    Optional[float]  = None,  # → ts
        type:         Optional[str]    = None,  # → store
        text_content: Optional[str]   = None,  # → preview
        file_path:    Optional[str]   = None,  # → thumb
        **_ignored,
    ) -> str:
        if record_id is None:
            record_id = id or str(uuid.uuid4())
        if ts is None:
            if _ignored.get("tier") == "undated":
                ts = 0.0
            else:
                ts = timestamp if timestamp is not None else time.time()
        if store is None:
            store = type or "unknown"
        if preview is None:
            preview = text_content
        if thumb is None:
            thumb = file_path
        with self._conn() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO timeline
                   (record_id, ts, store, label, preview,
                    video_file, video_time_s, thumb)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (record_id, ts, store, label, preview,
                 video_file, video_time_s, thumb),
            )
        return record_id

    def register_batch(self, items: list[dict]) -> None:
        """Register a batch of timeline records in a single transaction."""
        batch_args = []
        for it in items:
            record_id = it.get("record_id") or it.get("id") or str(uuid.uuid4())
            ts = it.get("ts")
            if ts is None:
                ts = it.get("timestamp")
            if ts is None:
                if it.get("tier") == "undated":
                    ts = 0.0
                else:
                    ts = time.time()
            store = it.get("store") or it.get("type") or "unknown"
            label = it.get("label")
            preview = it.get("preview") or it.get("text_content")
            video_file = it.get("video_file") or it.get("video_filename")
            video_time_s = it.get("video_time_s")
            thumb = it.get("thumb") or it.get("file_path")
            batch_args.append((record_id, ts, store, label, preview, video_file, video_time_s, thumb))

        with self._conn() as conn:
            conn.executemany(
                """INSERT OR REPLACE INTO timeline
                   (record_id, ts, store, label, preview,
                    video_file, video_time_s, thumb)
                   VALUES (?,?,?,?,?,?,?,?)""",
                batch_args,
            )

    # ── read ──────────────────────────────────────────────────────────────────

    def get(self, record_id: str) -> Optional[dict]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM timeline WHERE record_id=?", (record_id,)
            ).fetchone()
        if row is None:
            return None
        d = dict(row)
        # Surface legacy field names expected by tools.py
        d.setdefault("id", d["record_id"])
        d.setdefault("timestamp", d["ts"])
        d.setdefault("type", d["store"])
        d.setdefault("text_content", d.get("preview"))
        d.setdefault("video_filename", d.get("video_file"))
        d["tier"] = "undated" if d["ts"] == 0.0 else "timed"
        return d

    def query_window(
        self,
        start_ts: float,
        end_ts:   float,
        types:    Optional[list[str]] = None,
        limit:    int = 50,
    ) -> list[dict]:
        with self._conn() as conn:
            if types:
                ph   = ",".join("?" * len(types))
                rows = conn.execute(
                    f"SELECT * FROM timeline WHERE ts BETWEEN ? AND ? "
                    f"AND store IN ({ph}) ORDER BY ts LIMIT ?",
                    [start_ts, end_ts, *types, limit],
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM timeline WHERE ts BETWEEN ? AND ? "
                    "ORDER BY ts LIMIT ?",
                    (start_ts, end_ts, limit),
                ).fetchall()
        return [self._row(r) for r in rows]

    def around(
        self,
        ts:       float,
        radius_s: float = 7200.0,
        types:    Optional[list[str]] = None,
        limit:    int = 50,
    ) -> list[dict]:
        """Records within ±radius_s of ts, sorted closest-first. Skips ts=0."""
        rows = self.query_window(max(1.0, ts - radius_s), ts + radius_s,
                                 types=types, limit=limit)
        rows = [r for r in rows if r.get("ts", 0) > 0]
        rows.sort(key=lambda r: abs(r.get("ts", 0) - ts))
        return rows

    def span(self) -> dict:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT MIN(ts) AS lo, MAX(ts) AS hi FROM timeline WHERE ts > 0"
            ).fetchone()
        return {"first": row["lo"], "last": row["hi"]}

    def count(self) -> int:
        with self._conn() as conn:
            return conn.execute("SELECT COUNT(*) FROM timeline").fetchone()[0]

    def count_by_type(self) -> dict:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT store, COUNT(*) as n FROM timeline GROUP BY store"
            ).fetchall()
        return {r["store"]: r["n"] for r in rows}

    def sync(self) -> int:
        """No-op — kept for backward compatibility. Writes are now immediate."""
        return 0

    def clear(self, types: Optional[list[str]] = None) -> int:
        with self._conn() as conn:
            if types:
                ph   = ",".join("?" * len(types))
                rows = conn.execute(
                    f"DELETE FROM timeline WHERE store IN ({ph})", types)
            else:
                rows = conn.execute("DELETE FROM timeline")
            return rows.rowcount

    # ── startup reconcile (one-time backward compat) ─────────────────────────

    def reconcile_from_jsonl(
        self,
        meta_path:         Optional[Path] = None,
        notes_path:        Optional[Path] = None,
        chat_path:         Optional[Path] = None,
        text_path:         Optional[Path] = None,
        text_undated_path: Optional[Path] = None,
    ) -> None:
        """Read backing jsonl files once at startup and INSERT OR IGNORE any
        records not yet in the timeline table.  After this call, all new writes
        go through register() so the table stays current without re-scanning."""
        n = 0
        if meta_path and meta_path.exists():
            n += self._reconcile_meta(meta_path)
        if notes_path and notes_path.exists():
            n += self._reconcile_notes(notes_path)
        if chat_path and chat_path.exists():
            n += self._reconcile_chat(chat_path)
        if text_path and text_path.exists():
            n += self._reconcile_text(text_path, "profile_text")
        if text_undated_path and text_undated_path.exists():
            n += self._reconcile_text(text_undated_path, "profile_text")
        logger.info(
            "MemoryRegistry: %d total records (%s)%s",
            self.count(),
            ", ".join(f"{v} {k}" for k, v in self.count_by_type().items()),
            f" (+{n} reconciled)" if n else "",
        )

    # Alias used by server.py
    def initial_load(
        self,
        meta_path:         Optional[Path] = None,
        notes_path:        Optional[Path] = None,
        chat_path:         Optional[Path] = None,
        text_path:         Optional[Path] = None,
        text_undated_path: Optional[Path] = None,
    ) -> None:
        self.reconcile_from_jsonl(
            meta_path=meta_path, notes_path=notes_path,
            chat_path=chat_path, text_path=text_path,
            text_undated_path=text_undated_path,
        )

    def _reconcile_meta(self, path: Path) -> int:
        count = 0
        with self._conn() as conn:
            try:
                with open(path, encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            rec  = json.loads(line)
                            mid  = rec.get("memory_id") or str(uuid.uuid4())
                            vf   = rec.get("video_filename")
                            conn.execute(
                                """INSERT OR IGNORE INTO timeline
                                   (record_id, ts, store, label, thumb,
                                    video_file, video_time_s)
                                   VALUES (?,?,?,?,?,?,?)""",
                                (mid, rec.get("timestamp", 0.0),
                                 "video" if vf else "visual",
                                 rec.get("label"),
                                 f"thumbnails/{mid}.jpg",
                                 vf, rec.get("video_time_s")),
                            )
                            count += 1
                        except Exception:
                            pass
            except Exception as exc:
                logger.warning("reconcile meta: %s", exc)
        return count

    def _reconcile_notes(self, path: Path) -> int:
        count = 0
        with self._conn() as conn:
            try:
                with open(path, encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            rec = json.loads(line)
                            nid = rec.get("note_id") or str(uuid.uuid4())
                            conn.execute(
                                """INSERT OR IGNORE INTO timeline
                                   (record_id, ts, store, label, preview)
                                   VALUES (?,?,?,?,?)""",
                                (nid, rec.get("timestamp", 0.0),
                                 "notes", rec.get("label"),
                                 rec.get("note")),
                            )
                            count += 1
                        except Exception:
                            pass
            except Exception as exc:
                logger.warning("reconcile notes: %s", exc)
        return count

    def _reconcile_chat(self, path: Path) -> int:
        count = 0
        with self._conn() as conn:
            try:
                with open(path, encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            rec = json.loads(line)
                            mid = rec.get("memory_id") or str(uuid.uuid4())
                            conn.execute(
                                """INSERT OR IGNORE INTO timeline
                                   (record_id, ts, store, label, preview)
                                   VALUES (?,?,?,?,?)""",
                                (mid, rec.get("timestamp", 0.0),
                                 "chat", rec.get("role"),
                                 rec.get("text")),
                            )
                            count += 1
                        except Exception:
                            pass
            except Exception as exc:
                logger.warning("reconcile chat: %s", exc)
        return count

    def _reconcile_text(self, path: Path, default_store: str) -> int:
        count = 0
        with self._conn() as conn:
            try:
                with open(path, encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            rec = json.loads(line)
                            mid = rec.get("memory_id") or str(uuid.uuid4())
                            conn.execute(
                                """INSERT OR IGNORE INTO timeline
                                   (record_id, ts, store, label, preview)
                                   VALUES (?,?,?,?,?)""",
                                (mid, rec.get("timestamp") or 0.0,
                                 rec.get("kind", default_store),
                                 rec.get("role") or rec.get("title"),
                                 rec.get("text")),
                            )
                            count += 1
                        except Exception:
                            pass
            except Exception as exc:
                logger.warning("reconcile text: %s", exc)
        return count

    # ── helpers ───────────────────────────────────────────────────────────────

    def _row(self, row: sqlite3.Row) -> dict:
        """Convert a Row to a dict with legacy aliases for tools.py compatibility."""
        d = dict(row)
        d["id"]            = d["record_id"]
        d["timestamp"]     = d["ts"]
        d["type"]          = d["store"]
        d["text_content"]  = d.get("preview")
        d["video_filename"] = d.get("video_file")
        d["tier"]          = "undated" if d["ts"] == 0.0 else "timed"
        return d
