# TRACE Resume Search Application

An open-source, enterprise-grade autonomous recruiter agent powered by the **TRACE Binary Vector Database**. Describe a role in plain language, and the agent will recursively plan, search, cross-reference, and rank candidate resumes matching the criteria.

---

## Key Features

- 🔍 **Autonomous Search Agent**: Implements a strict `PLAN -> EXECUTE -> SYNTHESIZE` multi-turn LLM reasoning loop to query the index and compile recommendations.
- 📂 **Recursive Ingestion**: Batch drop PDFs, DOCX, TXT files, nested folders, or ZIP archives directly into the browser for automated vectorization and storage.
- 🤖 **Multi-Backend LLM Interface**:
  - **Gemini Cloud API** (Default, using `gemini-2.5-flash`).
  - **Local vLLM Server** (Run models like `Qwen 2.5 3B`, `Qwen 3.5 9B`, or `Phi-4-mini` locally on your CPU or GPU).
- ⚙️ **Interactive Settings UI**: Dynamically swap LLM backends, configure model endpoints, select presets, and test local model connection directly in the UI.
- 🛡️ **Hardened Security**:
  * **Zip Slip Defense**: Checks archive extraction offsets and path targets to prevent traversal escapes.
  * **Path Traversal Shield**: Standardizes document uploads and link-to-view vault access using safe basenames and directory restrictions.
  * **Prompt Injection Neutralization**: Strips invisible bidi control characters and redacts prompt injection keywords during resume ingestion.
  * **Non-Root Execution**: Backend containers run under a secure, limited-privilege system user (`appuser`).

---

## Prerequisites

- **Docker Desktop** (or Docker Engine with Compose v2)
- **NVIDIA Container Toolkit** (Optional, if you wish to run accelerated vLLM local inference)
- **Google Gemini API Key** (Optional, if using the Gemini cloud backend)

---

## Quick Start (One-Click, macOS)

The fastest path. In Finder, **double-click `Launch TRACE.command`**. It is
idempotent and does everything for you:

1. Starts Docker Desktop if it isn't running.
2. Writes config (`backend/.env` + a clean `trace_idx/settings.json`) on first run.
3. Starts the **host Ollama** LLM (Metal-accelerated), pulling `qwen2.5:3b` if needed.
4. Builds and launches the app, then opens <http://localhost:8000>.

The app **starts with a clean, empty index** — upload resumes in the UI to build
one. To wipe the index back to empty later (current data is backed up first),
double-click **`Reset Index.command`**.

Prefer a terminal? The same logic runs from the command line:
```bash
./scripts/launch.sh        # install (if needed) + launch
RESET_INDEX=1 ./scripts/launch.sh   # launch with a fresh empty index
./scripts/reset_index.sh   # just reset the index to empty
```

### Offline / air-gapped use (local model cache)

The app uses **two** models: the **LLM** (`qwen2.5:3b` on host Ollama) and a
text **embedding** model (`all-mpnet-base-v2`, loaded inside the container for the
index). Both normally download from the internet on first use. To run without
internet, pre-download them once into a local cache:

```bash
./scripts/cache_models.sh
```

This populates `model_cache/`:
- `model_cache/huggingface/` — the embedding model, bind-mounted into the
  container (so it is **not** re-downloaded on rebuilds).
- `model_cache/ollama/` — a portable copy of the LLM blobs; `launch.sh` restores
  them into Ollama instead of pulling.

After seeding, launch fully offline (any network model fetch becomes an error,
not a silent download):
```bash
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 ./scripts/launch.sh
```

> `model_cache/` is git/Docker-ignored. To ship a truly air-gapped bundle, copy
> the whole project folder **including** `model_cache/` to the target machine.

> First launch must be on host Ollama bound to all interfaces so the container
> can reach it — the launcher starts it with `OLLAMA_HOST=0.0.0.0:11434`
> automatically. If you start Ollama yourself, use the same bind.

---

## Quick Start (Interactive Setup Wizard)

Prefer to choose backend/model interactively (or on Windows)? This repository also
includes a cross-platform setup wizard that cleans configuration cache, sets up
parameters, spins up the docker containers, and opens the Search window.

### For Windows (PowerShell)
Open PowerShell in the project directory and run:
```powershell
Set-ExecutionPolicy Bypass -Scope Process -Force
.\setup.ps1
```

### For Linux / macOS
Open a terminal in the project directory and run:
```bash
chmod +x setup.sh
./setup.sh
```

---

## Local LLM Model Configuration

The `docker-compose.yml` ships a ready-to-run local LLM backend (the `vllm`
service). It uses **[Ollama](https://ollama.com)** rather than the upstream
`vllm/vllm-openai` image, because that image is CUDA-only and does not run on
Apple Silicon. Ollama exposes the same OpenAI-compatible `/v1` API (with tool
calling), so the rest of the stack is unchanged. The service is named `vllm` and
listens on `:8000`, matching the app's default endpoint `http://vllm:8000/v1`.

```bash
docker compose up --build
```

On first boot the `vllm` service pulls `qwen2.5:3b` into a named volume
(`ollama_models`); this takes a few minutes. The `app` service waits for that to
finish (via a health check) before starting, so the UI will not show a
"Connection error". To use a different model, change `vllm_model` in the
Settings UI (or edit the entrypoint's `ollama pull <tag>` in
[docker-compose.yml](docker-compose.yml)) to any Ollama tag, e.g. `qwen2.5:7b`.

### Faster: run Ollama natively on macOS (Metal GPU)

Docker Desktop on macOS **cannot** pass through the Metal GPU, so the container
above runs CPU-only and is slow. For real speed, run Ollama on the host instead:

1. Comment out the `vllm` service (and the `depends_on` block under `app`) in
   `docker-compose.yml`, then start the host server:
   ```bash
   ollama pull qwen2.5:3b
   OLLAMA_HOST=0.0.0.0:11434 ollama serve
   ```
2. Point the app at the host. Inside the container, the host is reachable at
   `host.docker.internal`, which is **not** on the SSRF allow-list by default, so
   add it in `backend/.env`:
   ```
   TRACE_VLLM_ALLOWED_HOSTS=localhost,127.0.0.1,::1,vllm,host.docker.internal
   ```
3. In the Settings UI set the endpoint to `http://host.docker.internal:11434/v1`
   and the model to `qwen2.5:3b`.

---

## Manual Installation (No Scripts)

If you prefer to configure the stack manually:

1. **Configure Environment**:
   Create a `backend/.env` file with:
   ```env
   GEMINI_API_KEY=your_key_here
   TRACE_INDEX_DIR=../trace_idx
   ```
2. **Build and Run**:
   ```bash
   docker-compose up --build
   ```
3. **Access the Web App**:
   Navigate to `http://localhost:8000`.

---

## License

This project is open-source and licensed under the MIT License.
