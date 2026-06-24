"""raw — bring-your-own float32[D] at any dimension. Sign-bit quantized to ceil(D/8) B.

Width is fixed by the first ingested vector and persisted to a small config sidecar so
subsequent loads parse the index at the right stride.
"""
from __future__ import annotations

import json
import math

import numpy as np

from .base import FamilyStore


class RawFamily(FamilyStore):
    name = "raw"
    encoder_name = "raw"

    def __init__(self, index_dir, engine, timeline) -> None:
        super().__init__(index_dir, engine, timeline)
        self.config_path = self.index_dir / f"{self.name}_index.config.json"
        if self.config_path.exists():
            cfg = json.loads(self.config_path.read_text())
            self.sig_bytes = int(cfg["sig_bytes"])
            self.sig_bits = self.sig_bytes * 8

    def _set_width(self, dim: int) -> None:
        sb = math.ceil(dim / 8)
        self.sig_bytes = sb
        self.sig_bits = sb * 8
        self.config_path.write_text(json.dumps({"dim": int(dim), "sig_bytes": sb}))

    def _as_vec(self, content) -> np.ndarray:
        return np.asarray(content, dtype=np.float32).reshape(-1)

    def _encode_ingest(self, content):
        v = self._as_vec(content)
        if not self.config_path.exists():
            self._set_width(v.shape[0])
        elif v.shape[0] != self.sig_bits:
            raise ValueError(
                f"raw family fixed at dim {self.sig_bits}; got vector of dim {v.shape[0]}"
            )
        return v

    def _encode_query(self, query):
        return self._as_vec(query)

    def _quantize(self, vec):
        from .. import quantizer
        return quantizer.quantize_raw(vec)
