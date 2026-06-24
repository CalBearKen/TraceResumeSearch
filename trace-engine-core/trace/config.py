"""Env-var configuration for the TRACE SDK (mirrors trace_core.config).

Resolution order per TRACE_SDK_API_Spec.md §6: constructor args override env vars,
env vars override defaults. This module only resolves the env/default layer; the
constructor-arg override is applied in trace.index.TraceIndex.
"""
from __future__ import annotations

import os
from pathlib import Path


def _home_trace() -> Path:
    return Path(os.path.expanduser("~")) / ".trace"


# Index + license locations
TRACE_INDEX_DIR = Path(os.environ.get("TRACE_INDEX_DIR", str(_home_trace() / "default_index")))
TRACE_LICENSE_DIR = Path(os.environ.get("TRACE_LICENSE_DIR", str(_home_trace())))

# License / cloud
TRACE_AUTH_CLIENT_ID = os.environ.get("TRACE_AUTH_CLIENT_ID", "")
TRACE_CLOUD_URL = os.environ.get("TRACE_CLOUD_URL", "https://api.trace.ai")
TRACE_OFFLINE = os.environ.get("TRACE_OFFLINE", "").strip() in ("1", "true", "yes")

# Engine / encoders
TRACE_ENCODER_DEVICE = os.environ.get("TRACE_ENCODER_DEVICE", "cpu")
TRACE_ENGINE_BACKEND = os.environ.get("TRACE_ENGINE_BACKEND", "software")  # software | fpga

# Logging
TRACE_LOG_LEVEL = os.environ.get("TRACE_LOG_LEVEL", "WARNING")

# Default check-in cadence / grace (seconds)
CHECKIN_INTERVAL_S = 72 * 3600
OFFLINE_GRACE_S = 72 * 3600


def license_path() -> Path:
    """Path to the on-disk license cache (~/.trace/license.json by default)."""
    return Path(TRACE_LICENSE_DIR) / "license.json"
