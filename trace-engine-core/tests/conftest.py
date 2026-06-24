"""Test bootstrap: put the repo root (for `trace`) and src/ (for `trace_core`) on sys.path.

This lets the suite run without an editable install. The repo root is inserted first so
the local `trace` package shadows the stdlib `trace` module for these tests.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
for p in (str(ROOT), str(SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)
