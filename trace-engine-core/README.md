# trace-engine-core

Standalone extraction of the **TRACE** binary vector search engine — the clean
starting point for the TRACE SDK, cloud demo service, and FPGA accelerator.

TRACE (**T**emporal **R**etrieval with **A**ligned **C**ross-modal **E**mbeddings)
compresses dense float embeddings into compact binary signatures (32× smaller),
then searches them with vectorized XOR + popcount Hamming distance — O(N) linear,
streaming-append, CPU-only, no GPU, no network.

## Layout

```
trace-engine-core/
├── trace/              # trace-sdk package (wraps trace_core; `pip install trace-sdk`)
│   ├── index.py            # TraceIndex facade (public API)
│   ├── families/           # visual, text_dated, text_semantic, gif_mood, persona, raw
│   ├── timeline.py         # TimelineRegistry + recall_at_time (cross-modal pivot)
│   ├── _engine/            # HammingEngine + protected-blob loader / anti-tamper
│   ├── mcp/                # FastMCP server (7 tools)
│   └── cli/                # `trace` CLI (auth, index, mcp, benchmark)
├── src/trace_core/      # Python engine source (extracted verbatim, reference)
│   ├── sricp.py             # canonical engine: quantize, hamming_batch, search,
│   │                        #   append_entry (atomic fsync), diagnose/realign
│   ├── quantizer.py         # quantize() float32->uint8, hamming_distance_batch,
│   │                        #   signature_to_hex, QUANTIZER_VERSION="sricp_sign_v1"
│   ├── encoder.py           # all-mpnet-base-v2 text encoder (768-dim)
│   ├── clip_encoder.py      # CLIP ViT-B/32 image+text encoder (512-dim)
│   ├── visual_memory.py     # VisualMemory: CLIP index, TTL, thumbnails, threadsafe
│   ├── group_registry.py    # per-group isolation, federated search
│   ├── memory_registry.py   # SQLite timeline (ts join key) -> recall_at_time
│   ├── sricp_engine.py      # production hex-signature search engine
│   ├── float_engine.py      # exact float cosine baseline
│   ├── hnsw_engine.py       # HNSW ANN baseline
│   ├── models.py            # SearchResult / SearchResponse schemas
│   ├── config.py            # env-var config pattern
│   └── trace_engine_v2.py   # v2 reference (adaptive quantization, mmap)
├── native/              # C / C++ performance kernels
│   ├── hamming_popcnt.c     # __builtin_popcountll batch kernel (~400M ops/sec)
│   └── trace_search_v2.cpp  # v2 C++ reference search
├── hdl/                 # FPGA accelerator (design docs + skeleton; NOT built yet)
│   ├── rtl/                 # Verilog-2005 module stubs
│   ├── ref/                 # Python golden reference model
│   ├── tb/                  # cocotb testbench stubs
│   ├── constraints/         # iCE40 / ECP5 pin maps
│   └── Makefile             # verilator/icarus/yosys/nextpnr targets
├── docs/
│   ├── technical/           # extracted TRACE technical papers + benchmarks
│   └── sdk/                 # NEW design docs (PRD, TDD, API, REST, MCP, FPGA, ...)
```

## Status

The **trace-sdk** package (`trace/`) is implemented and tested: `TraceIndex`, the five
families + `raw`, cross-modal `recall_at_time`, the `trace` CLI, and the 7-tool MCP
server are working (Phases 0–5), along with the AES-256-GCM engine-blob + anti-tamper
machinery (Phase 7). The license/OAuth subsystem (Phase 6) and `cibuildwheel` CI
(Phase 8) are not built yet. The `hdl/` FPGA tree is a separate track. See
`docs/sdk/TRACE_BUILD_KICKSTART.md` and the SDK quickstart below.

> Note: the native popcount lib ships as a Linux/ARM `.so`; on Windows (no compiled
> `.dll`) search uses the numpy fallback (~4 ms @ 10K vs the <3 ms native path).

## SDK quickstart

```bash
pip install -e ".[dev,text,visual,mcp]"      # editable dev install
trace index create -d ~/.trace/idx -f text_dated,text_semantic,visual,persona
trace index ingest "the harbor was foggy" -F text_dated -l harbor -d ~/.trace/idx
trace index search "misty docks" -F text_dated -d ~/.trace/idx
trace mcp                                     # MCP server (stdio)
# register with Claude Code:  claude mcp add trace -- trace mcp
```

```python
import time, trace
with trace.TraceIndex("~/my_index", families=["text_dated", "visual"],
                      require_license=False) as idx:
    idx.ingest("Met Dana at the harbor.", family="text_dated",
               timestamp=time.time(), label="harbor")
    for r in idx.search("foggy day by the water", family="text_dated"):
        print(r.rank, r.confidence, r.preview)
```

Run tests with `python -m pytest` — no install needed; `tests/conftest.py` puts both the
repo root (`trace`) and `src/` (`trace_core`) on `sys.path`.

## Documentation

Full user documentation lives in **[`docs/sdk/guide/`](docs/sdk/guide/README.md)**:

| Guide | |
|---|---|
| [Getting started](docs/sdk/guide/getting-started.md) | install, first index, ingest + search |
| [Concepts](docs/sdk/guide/concepts.md) | families, signatures, confidence, the timeline |
| [Python API](docs/sdk/guide/python-api.md) | every `TraceIndex` method, models, exceptions |
| [CLI](docs/sdk/guide/cli.md) | `trace auth / index / mcp / benchmark` |
| [MCP server](docs/sdk/guide/mcp.md) | the 7 tools + Claude Code registration |
| [Building agents](docs/sdk/guide/agents.md) | tool contracts, multi-agent memory |
| [Configuration](docs/sdk/guide/configuration.md) | every environment variable |
| [Engine, platforms & builds](docs/sdk/guide/engine-and-builds.md) | native kernel, protected mode, Docker build host, OS support |
| [Development & testing](docs/sdk/guide/development.md) | tests, layout, status, conventions |
| [Troubleshooting & FAQ](docs/sdk/guide/troubleshooting.md) | common errors and fixes |

The original design specs (PRD, technical design, API/MCP/agent specs) are in
[`docs/sdk/`](docs/sdk/); the guide above documents what is actually implemented.

## Provenance

Extracted from the DayDream / SRICP repository. The Python and C sources are the
production engine and are reused (wrapped, compiled, accelerated) — not rewritten.

## License

Proprietary. All rights reserved. Internal design artifacts.
