"""Optional FT601 USB3 FPGA backend for Hamming search.

Drop-in for the software path: exposes the same `search(index, query, k)` contract
as the in-process kernel (TRACE_Technical_Design.md §5, §10). Activated via
`engine_backend="fpga"` / TRACE_ENGINE_BACKEND=fpga. Not yet implemented — the
FPGA datapath lives under hdl/ and is brought up separately.
"""
from __future__ import annotations

import numpy as np


class FpgaBackend:
    def __init__(self) -> None:
        raise NotImplementedError(
            "FPGA backend not yet implemented. Use engine_backend='software' "
            "(the FT601 datapath is under hdl/ and brought up independently)."
        )

    def search(self, index: np.ndarray, query: np.ndarray, k: int):
        raise NotImplementedError

    def close(self) -> None:
        return None
