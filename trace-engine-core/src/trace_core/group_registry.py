"""Registry of named visual memory groups.

Each group is persisted as a subdirectory:
    data/groups/{group_id}/.group           ← display name (plain text)
    data/groups/{group_id}/.settings.json   ← GroupSettings (TTL, immutable)
    data/groups/{group_id}/thumbnails/      ← JPEG frame thumbnails
    data/groups/{group_id}/videos/          ← ingested video files
    data/groups/{group_id}/index.bin        ← SRICP signatures (persistent)
    data/groups/{group_id}/metadata.jsonl   ← frame metadata (persistent)
"""
from __future__ import annotations

import json as _json
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from .visual_memory import VisualMemory

_SLUG = re.compile(r"[^a-z0-9_-]+")


def _slugify(name: str) -> str:
    s = _SLUG.sub("-", name.lower().strip()).strip("-")
    return s[:48] or "group"


class GroupSettings:
    """Persistent per-group settings: retention TTL and immutability flag."""

    __slots__ = ("ttl_seconds", "immutable")

    def __init__(self, ttl_seconds: Optional[float] = None, immutable: bool = False):
        self.ttl_seconds = ttl_seconds   # None = keep forever
        self.immutable   = immutable

    @classmethod
    def load(cls, path: Path) -> "GroupSettings":
        if not path.exists():
            return cls()
        try:
            d = _json.loads(path.read_text())
            return cls(
                ttl_seconds=d.get("ttl_seconds"),
                immutable=bool(d.get("immutable", False)),
            )
        except Exception:
            return cls()

    def save(self, path: Path) -> None:
        path.write_text(_json.dumps({"ttl_seconds": self.ttl_seconds, "immutable": self.immutable}))

    def to_dict(self) -> dict:
        return {"ttl_seconds": self.ttl_seconds, "immutable": self.immutable}


class GroupRegistry:
    """One VisualMemory per named group, plus federated search across all groups."""

    def __init__(self, groups_dir: Path):
        self.groups_dir = groups_dir
        self.groups_dir.mkdir(parents=True, exist_ok=True)
        self._groups:       Dict[str, VisualMemory]   = {}
        self._names:        Dict[str, str]            = {}   # group_id → display name
        self._settings:     Dict[str, GroupSettings]  = {}   # group_id → settings
        self._mid_to_group: Dict[str, str]            = {}   # memory_id → group_id
        self._lock = threading.RLock()
        self._load_existing()

    # ── Startup ───────────────────────────────────────────────────────────────

    def _load_existing(self) -> None:
        """Mount any group directories that already exist on disk."""
        for d in sorted(self.groups_dir.iterdir()):
            if d.is_dir() and (d / ".group").exists():
                self._mount(d.name, (d / ".group").read_text().strip() or d.name)

    def _mount(self, group_id: str, name: str) -> VisualMemory:
        gdir     = self.groups_dir / group_id
        (gdir / "videos").mkdir(parents=True, exist_ok=True)
        thumb_dir = gdir / "thumbnails"
        settings  = GroupSettings.load(gdir / ".settings.json")
        mem = VisualMemory(
            thumb_dir,
            post_ingest_cb=lambda mid, gid=group_id: self._mid_to_group.__setitem__(mid, gid),
            data_dir=gdir,
            ttl_seconds=settings.ttl_seconds,
        )
        self._groups[group_id]   = mem
        self._names[group_id]    = name
        self._settings[group_id] = settings
        return mem

    # ── CRUD ──────────────────────────────────────────────────────────────────

    def create(self, name: str) -> str:
        """Create a new group; returns its group_id (URL-safe slug)."""
        base = _slugify(name)
        gid  = base
        n    = 1
        with self._lock:
            while gid in self._groups:
                gid = f"{base}-{n}"; n += 1
            gdir = self.groups_dir / gid
            gdir.mkdir(parents=True, exist_ok=True)
            (gdir / ".group").write_text(name)
            self._mount(gid, name)
        return gid

    def ensure_default(self) -> str:
        """Ensure at least one group exists; return its id."""
        with self._lock:
            if "default" in self._groups:
                return "default"
            if self._groups:
                return next(iter(self._groups))
        return self.create("default")

    def delete(self, group_id: str) -> None:
        with self._lock:
            if group_id not in self._groups:
                raise KeyError(group_id)
            settings = self._settings.get(group_id, GroupSettings())
            if settings.immutable:
                raise ValueError(f"Group '{group_id}' is immutable and cannot be deleted")
            mem = self._groups.pop(group_id)
            self._names.pop(group_id, None)
            self._settings.pop(group_id, None)
            for m in mem._meta:
                self._mid_to_group.pop(m["memory_id"], None)
        shutil.rmtree(self.groups_dir / group_id, ignore_errors=True)

    def get(self, group_id: str) -> VisualMemory:
        if group_id not in self._groups:
            raise KeyError(f"Group '{group_id}' not found")
        return self._groups[group_id]

    def list(self) -> List[dict]:
        with self._lock:
            return [
                {
                    "group_id": gid,
                    "name":     self._names[gid],
                    "count":    self._groups[gid].count,
                    "settings": self._settings.get(gid, GroupSettings()).to_dict(),
                }
                for gid in self._groups
            ]

    # ── Settings ──────────────────────────────────────────────────────────────

    def erase_memories(self, group_id: str) -> int:
        """Clear all ingested frames for a group; leaves group directory and videos intact."""
        mem   = self.get(group_id)
        count = mem.clear()
        with self._lock:
            stale = [mid for mid, gid in self._mid_to_group.items() if gid == group_id]
            for mid in stale:
                del self._mid_to_group[mid]
        return count

    def get_settings(self, group_id: str) -> GroupSettings:
        if group_id not in self._groups:
            raise KeyError(group_id)
        return self._settings.get(group_id, GroupSettings())

    def update_settings(
        self,
        group_id: str,
        ttl_seconds: Optional[float],
        immutable: bool,
    ) -> GroupSettings:
        if group_id not in self._groups:
            raise KeyError(group_id)
        settings = GroupSettings(ttl_seconds=ttl_seconds, immutable=immutable)
        settings.save(self.groups_dir / group_id / ".settings.json")
        self._settings[group_id] = settings
        self._groups[group_id].set_ttl(ttl_seconds)
        return settings

    # ── Path helpers ──────────────────────────────────────────────────────────

    def videos_dir(self, group_id: str) -> Path:
        d = self.groups_dir / group_id / "videos"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def thumbnail_path(self, memory_id: str) -> Optional[Path]:
        gid = self._mid_to_group.get(memory_id)
        if gid and gid in self._groups:
            return self._groups[gid].thumbnail_path(memory_id)
        # Fallback: scan all groups (slow path, only on cold start before re-ingest)
        for gid2, mem in self._groups.items():
            p = mem.thumbnail_path(memory_id)
            if p.exists():
                self._mid_to_group[memory_id] = gid2
                return p
        return None

    # ── Search ────────────────────────────────────────────────────────────────

    def search_group(self, group_id: str, sig: np.ndarray, k: int) -> Tuple[List[dict], float]:
        """Search within a single group."""
        mem = self.get(group_id)
        results, ms = mem.search(sig, k=k)
        gname = self._names.get(group_id, group_id)
        for r in results:
            r["group_id"]   = group_id
            r["group_name"] = gname
        return results, ms

    def search_all(self, sig: np.ndarray, k: int) -> Tuple[List[dict], float]:
        """Federated search across all groups; re-ranks by Hamming distance."""
        t0 = time.perf_counter()
        with self._lock:
            items = list(self._groups.items())
        bucket: List[dict] = []
        for gid, mem in items:
            hits, _ = mem.search(sig, k=k)
            gname = self._names.get(gid, gid)
            for r in hits:
                r["group_id"]   = gid
                r["group_name"] = gname
                bucket.append(r)
        bucket.sort(key=lambda r: r["hamming"])
        for i, r in enumerate(bucket[:k]):
            r["rank"] = i + 1
        return bucket[:k], (time.perf_counter() - t0) * 1000.0

    # ── Recent feed ───────────────────────────────────────────────────────────

    def recent(self, n: int = 30, group_id: Optional[str] = None) -> List[dict]:
        if group_id:
            mem = self.get(group_id)
            items = mem.recent(n)
            gname = self._names.get(group_id, group_id)
            for m in items:
                m["group_id"]   = group_id
                m["group_name"] = gname
            return items
        with self._lock:
            snapshot = list(self._groups.items())
        all_items: List[dict] = []
        for gid, mem in snapshot:
            gname = self._names.get(gid, gid)
            for m in mem.recent(n):
                m2 = dict(m)
                m2["group_id"]   = gid
                m2["group_name"] = gname
                all_items.append(m2)
        all_items.sort(key=lambda m: m["timestamp"], reverse=True)
        return all_items[:n]

    # ── Aggregate status ──────────────────────────────────────────────────────

    @property
    def total_count(self) -> int:
        return sum(m.count for m in self._groups.values())

    def cam_status(self) -> dict:
        """Return camera stats from whichever group has an active camera (if any)."""
        for mem in self._groups.values():
            if mem.cam_running:
                return {
                    "cam_running":      True,
                    "frames_captured":  mem.frames_captured,
                    "frames_ingested":  mem.frames_ingested,
                    "ingest_fps":       mem.ingest_fps,
                    "cam_error":        mem.cam_error,
                }
        return {
            "cam_running":     False,
            "frames_captured": 0,
            "frames_ingested": self.total_count,
            "ingest_fps":      0.0,
            "cam_error":       None,
        }
