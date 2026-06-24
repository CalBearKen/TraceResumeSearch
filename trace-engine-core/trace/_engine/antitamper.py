"""Anti-tamper checks (Phase 7).

Env-gated: runs only when TRACE_ANTITAMPER=1, so normal/dev runs and the test suite are
unaffected (default returns None). On detection it zero-fills the engine region (via
loader.release) and raises TamperError. This is an honest deterrent against casual and
automated/AI reverse engineering — not cryptographically unbreakable (PRD §3.2).

Checks (TRACE_Technical_Design.md §2.3):
  - Linux: /proc/self/status TracerPid != 0
  - Windows: kernel32.IsDebuggerPresent()
  - Timing: a tight loop; grossly inflated wall time suggests single-stepping
"""
from __future__ import annotations

import os
import sys
import time


def _enabled() -> bool:
    return os.environ.get("TRACE_ANTITAMPER", "").strip() in ("1", "true", "yes")


def _debugger_present() -> bool:
    if sys.platform == "win32":
        try:
            import ctypes
            return bool(ctypes.windll.kernel32.IsDebuggerPresent())
        except Exception:
            return False
    try:
        with open("/proc/self/status", "r") as f:
            for line in f:
                if line.startswith("TracerPid:"):
                    return int(line.split()[1]) != 0
    except OSError:
        pass
    return False


def _timing_ok() -> bool:
    """A tight no-op loop; loose threshold to avoid false positives on slow CI."""
    start = time.perf_counter()
    acc = 0
    for i in range(1_000_000):
        acc ^= i
    elapsed = time.perf_counter() - start
    return elapsed < 2.0  # single-stepping inflates this by orders of magnitude


def check() -> None:
    """Run anti-tamper checks when enabled; raise TamperError on detection."""
    if not _enabled():
        return
    tampered = _debugger_present() or not _timing_ok()
    if tampered:
        try:
            from . import loader
            loader.release()
        except Exception:
            pass
        from ..models import TamperError
        raise TamperError("debugger or instrumentation detected; engine wiped")
