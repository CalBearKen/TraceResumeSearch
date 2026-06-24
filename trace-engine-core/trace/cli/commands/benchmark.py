"""`trace benchmark` — local latency benchmark for the software Hamming path."""
from __future__ import annotations

import time

import numpy as np
import typer

from trace._engine import HammingEngine, loader


def benchmark(
    n: int = typer.Option(10_000, "--n", "-n", help="number of indexed signatures"),
    sig_bytes: int = typer.Option(96, "--sig-bytes", help="64 (visual) or 96 (text)"),
    k: int = typer.Option(10, "--k", "-k"),
    iters: int = typer.Option(50, "--iters"),
) -> None:
    """Measure mean search latency over synthetic signatures."""
    rng = np.random.default_rng(0)
    index = rng.integers(0, 256, size=(n, sig_bytes), dtype=np.uint8)
    query = rng.integers(0, 256, size=(sig_bytes,), dtype=np.uint8)

    eng = HammingEngine()
    eng.search(index, query, k)  # warm up / lib load

    t0 = time.perf_counter()
    for _ in range(iters):
        eng.search(index, query, k)
    ms = (time.perf_counter() - t0) / iters * 1000.0

    path = "native popcount" if loader.load_engine_lib() is not None else "numpy fallback"
    typer.echo(f"n={n} sig_bytes={sig_bytes} k={k}: {ms:.3f} ms/search  [{path}]")
