"""trace_core — extracted TRACE binary vector search engine (reference sources).

These modules are the working, production-derived reference implementation of the
TRACE engine. The SDK (trace-sdk) wraps and compiles these; the FPGA accelerator
re-implements the hot path (quantize + hamming_batch) in hardware. Do not rewrite
these — they are the source of truth that the golden model and RTL must match
bit-for-bit.

Key entry points:
    quantizer.quantize(vec) -> uint8 signature
    quantizer.hamming_distance_batch(index, query) -> int32[N]
    sricp.search(index, meta, query, k) -> list[Match]
    memory_registry.MemoryRegistry.around(ts, radius_s) -> timeline rows
"""

__version__ = "0.1.0"
