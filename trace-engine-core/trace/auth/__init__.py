"""Auth / license subsystem.

Phase 2 ships a permissive stub so the functional SDK runs without a cloud backend.
Phase 6 replaces LicenseManager with the real device-flow + fingerprint + 72h check-in
+ key-split implementation (device_flow.py / license.py / token_cache.py).
"""
from __future__ import annotations

from typing import Optional


class LicenseManager:
    """Permissive dev stub. ensure_valid never blocks; status reports 'valid'."""

    def __init__(self, license_dir: Optional[str] = None) -> None:
        self.license_dir = license_dir

    def ensure_valid(self, offline_grace_hours: int = 72) -> None:
        # Phase 6: validate cached license, refresh server key-half, raise LicenseError.
        return None

    def status(self) -> str:
        # "valid" | "expiring" | "expired" | "offline_grace"
        return "valid"

    def last_checkin(self) -> Optional[float]:
        return None


__all__ = ["LicenseManager"]
