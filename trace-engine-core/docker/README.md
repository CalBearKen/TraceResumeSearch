# TRACE Dev Container

A reproducible Linux box with the **full open-source FPGA toolchain + Claude Code**,
for the golden-model-driven dev loop. The repo is mounted at `/work`; the host
filesystem outside the project is **not** mounted — so the agent is naturally
confined to the working directory.

## What's inside

| Category | Tools |
|---|---|
| Synthesis / P&R | `yosys`, `nextpnr-ice40`, `nextpnr-ecp5`, `icepack`/`iceprog`, `ecppack`, `openFPGALoader` |
| Simulation | `iverilog` (Icarus), `verilator`, `cocotb`, `pytest` |
| Waveforms (GUI) | `gtkwave` |
| Agent | `claude` (Claude Code CLI), Node 20 |
| Build | gcc/g++/make, python3 |

All FPGA tools come from **OSS CAD Suite** (one consistent bundle + python).

## Prerequisites

- **Docker Desktop** (already detected: v29, Compose v2).
- For **GUI / GTKWave on Windows**: an X server. Install **VcXsrv**, then launch
  **XLaunch → Multiple windows → Start no client → ✅ Disable access control**.
  (The terminal dev loop works fine **without** this — GUI is only for waveforms.)

## Quick start

```powershell
# Windows / PowerShell, from the repo root:
.\docker\run.ps1 -Build      # first time: builds image (~15-20 min), then enters container
.\docker\run.ps1             # subsequent runs
```
```bash
# Git Bash / WSL / Linux / macOS:
./docker/run.sh --build
./docker/run.sh
```
Or plain compose:
```bash
docker compose build
docker compose run --rm dev      # drops you into /work as bash
```

## Authenticate Claude Code (no browser needed)

The container **reuses your existing host login** — `docker-compose.yml` mounts
`%USERPROFILE%\.claude\.credentials.json` into the container, so `claude` is already
authenticated the moment it starts. Nothing to do, as long as you're logged in to
Claude Code on the host. (Verified: `claude -p` returns a response inside the container.)

- Token refresh is shared with the host (same account) — fine.
- **Linux/macOS hosts:** change `${USERPROFILE}` to `${HOME}` on that volume line.
- **Alternative (API/Console accounts):** instead set `ANTHROPIC_API_KEY` in
  `docker/.env` (see `docker/.env.example`); compose injects it.

## First time inside the container

```bash
claude            # already authenticated via the mounted host credential.

# sanity-check the toolchain:
yosys --version && nextpnr-ice40 --version && iverilog -V | head -1 \
  && verilator --version && gtkwave --version && python3 -c "import cocotb; print('cocotb', cocotb.__version__)" \
  && claude --version

# run the loop:
python hdl/ref/trace_ref.py      # golden model self-check
cd hdl && make lint && make test  # (once RTL/testbenches are fleshed out)
```

GTKWave windows open on your Windows desktop through the X server.

## Hand it to the agent

Inside the container:
```bash
claude
# then paste the primer from hdl/AGENT_FPGA_BUILD_PROMPT.md
```

## Notes

- **Internet:** on by default (pip/npm/git work). No flag needed.
- **GUI is optional:** `--no-gui` / `-NoGui` skips the DISPLAY wiring; the whole
  synth/sim/P&R loop is headless. Only `gtkwave` needs the X server.
- **Confinement:** because only `./` is mounted at `/work`, the container can't
  reach the rest of your disk — the container itself is the sandbox boundary.
- **`.claude/settings.local.json`** (the host sandbox config) is mounted in too;
  inside the container its OS-sandbox can't nest and will no-op harmlessly
  (`failIfUnavailable: false`). The container already provides the isolation.
- **Programming a board:** flashing a real iCEpi/ECP5 over USB needs USB
  passthrough, which Docker Desktop on Windows does not do natively. Do the
  flashing step (`make prog-ice`) from the host, or run the container under
  Linux with `--device`. The sim → synth → P&R loop is fully containerized.
- **Rebuild after toolchain bumps:** `docker compose build --no-cache`.

## SDK engine build host (separate, lean)

`Dockerfile.build` is a small Linux image (python:3.12 + gcc) for building and verifying
the **trace-sdk engine artifacts** — the native Hamming kernel and the AES-256-GCM
**encrypted engine blob** — and running the suite in protected mode (the path that's
skipped on Windows, where there's no compiler). Independent of the heavy FPGA dev image.

```bash
# from the repo root:
docker build -f docker/Dockerfile.build -t trace-build docker
docker run --rm -v "F:/trace-engine-core:/work" -w /work trace-build bash docker/build_engine.sh
# (Git Bash: prefix the run with MSYS_NO_PATHCONV=1 so the mount path isn't mangled)
```

`build_engine.sh` then: (1) `gcc` builds `_sricp_hamming.so`; (2) Cythonizes `core.pyx`
(toolchain proof); (3) encrypts the kernel into `trace/_engine/_engine_blob.bin` and
removes the plaintext kernel; (4) runs `TRACE_PROTECTED=1 pytest`, which decrypts the blob
into an in-memory `memfd` and loads it via `ctypes`. Text/MCP tests skip (no
sentence-transformers in this lean image). The emitted `_engine_blob.bin` is
platform-specific (Linux here) and is the artifact a manylinux wheel would ship.
