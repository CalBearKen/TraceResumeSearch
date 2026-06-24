#!/usr/bin/env bash
#
# TRACE Resume Search — one-click install & launch (macOS / Linux).
#
# Idempotent. On first run it lays down config + a clean empty index, makes sure
# Docker and the host Ollama LLM are up, then builds and launches the app and
# opens it in your browser. Re-running it just relaunches (your index is kept).
#
# Force a clean empty index on launch with:  RESET_INDEX=1 scripts/launch.sh
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

OLLAMA_MODEL="qwen2.5:3b"
OLLAMA_PORT="11434"
APP_URL="http://localhost:8000"

cyan(){ printf "\033[0;36m%s\033[0m\n" "$1"; }
green(){ printf "\033[0;32m%s\033[0m\n" "$1"; }
yellow(){ printf "\033[0;33m%s\033[0m\n" "$1"; }
red(){ printf "\033[0;31m%s\033[0m\n" "$1"; }

cyan "=================================================="
cyan "   TRACE Resume Search — one-click launcher"
cyan "=================================================="

# --------------------------------------------------------------------------- #
# 1. Docker is installed and running
# --------------------------------------------------------------------------- #
if ! command -v docker >/dev/null 2>&1; then
  red "[x] Docker is not installed."
  yellow "    Install Docker Desktop: https://www.docker.com/products/docker-desktop"
  exit 1
fi
if ! docker info >/dev/null 2>&1; then
  yellow "[!] Docker daemon is not running — trying to start Docker Desktop..."
  open -a Docker >/dev/null 2>&1 || true
  tries=60
  until docker info >/dev/null 2>&1; do
    tries=$((tries - 1))
    [ "$tries" -le 0 ] && { red "[x] Docker did not start. Start Docker Desktop and re-run."; exit 1; }
    sleep 2
  done
fi
green "[ok] Docker is running."

# --------------------------------------------------------------------------- #
# 2. Config files (.env allow-list + host-Ollama settings) and clean index dir
# --------------------------------------------------------------------------- #
ENV="backend/.env"
ALLOWLIST="TRACE_VLLM_ALLOWED_HOSTS=localhost,127.0.0.1,::1,vllm,host.docker.internal"
if [ ! -f "$ENV" ]; then
  {
    echo "TRACE_INDEX_DIR=../trace_idx"
    echo "$ALLOWLIST"
    echo "GEMINI_API_KEY="
  } > "$ENV"
  green "[ok] Created $ENV"
else
  grep -q '^TRACE_INDEX_DIR=' "$ENV"            || printf 'TRACE_INDEX_DIR=../trace_idx\n' >> "$ENV"
  grep -q '^TRACE_VLLM_ALLOWED_HOSTS=' "$ENV"   || printf '%s\n' "$ALLOWLIST" >> "$ENV"
fi

if [ "${RESET_INDEX:-0}" = "1" ]; then
  yellow "[!] RESET_INDEX=1 — wiping the index to a clean empty state..."
  "$ROOT/scripts/reset_index.sh"
fi

mkdir -p trace_idx/documents
if [ ! -f trace_idx/settings.json ]; then
  cat > trace_idx/settings.json <<'JSON'
{
  "backend": "vllm",
  "vllm_url": "http://host.docker.internal:11434/v1",
  "vllm_model": "qwen2.5:3b"
}
JSON
  green "[ok] Wrote clean trace_idx/settings.json (host Ollama backend)."
fi

# --------------------------------------------------------------------------- #
# 3. Host Ollama: installed, serving on 0.0.0.0 (so the container can reach it),
#    and the model is pulled. Running Ollama on the host gives Metal GPU
#    acceleration, which a container on macOS cannot get.
# --------------------------------------------------------------------------- #
if ! command -v ollama >/dev/null 2>&1; then
  red "[x] Ollama is not installed (needed for the local LLM backend)."
  yellow "    Install it: https://ollama.com/download   (or: brew install ollama)"
  yellow "    Alternatively use Gemini: set GEMINI_API_KEY in backend/.env and"
  yellow "    change trace_idx/settings.json \"backend\" to \"gemini\", then re-run."
  exit 1
fi

if ! curl -fsS -m 4 "http://localhost:${OLLAMA_PORT}/api/tags" >/dev/null 2>&1; then
  cyan "[+] Starting Ollama (bound to 0.0.0.0 so the container can reach it)..."
  OLLAMA_HOST="0.0.0.0:${OLLAMA_PORT}" nohup ollama serve >/tmp/ollama-trace.log 2>&1 &
  tries=30
  until curl -fsS -m 4 "http://localhost:${OLLAMA_PORT}/api/tags" >/dev/null 2>&1; do
    tries=$((tries - 1))
    [ "$tries" -le 0 ] && { red "[x] Ollama did not come up. See /tmp/ollama-trace.log"; exit 1; }
    sleep 1
  done
fi

if ! ollama list 2>/dev/null | grep -q "${OLLAMA_MODEL%%:*}"; then
  NAME="${OLLAMA_MODEL%%:*}"; TAG="${OLLAMA_MODEL##*:}"
  CACHED_MANIFEST="$ROOT/model_cache/ollama/manifests/registry.ollama.ai/library/$NAME/$TAG"
  DEST="${OLLAMA_MODELS:-$HOME/.ollama/models}"
  if [ -f "$CACHED_MANIFEST" ]; then
    cyan "[+] Restoring ${OLLAMA_MODEL} from local cache (offline — no download)..."
    mkdir -p "$DEST/manifests/registry.ollama.ai/library/$NAME" "$DEST/blobs"
    cp -f "$CACHED_MANIFEST" "$DEST/manifests/registry.ollama.ai/library/$NAME/$TAG"
    cp -n "$ROOT/model_cache/ollama/blobs/"* "$DEST/blobs/" 2>/dev/null || true
  else
    cyan "[+] Pulling model ${OLLAMA_MODEL} (first time only, ~1.9 GB)..."
    yellow "    Tip: run ./scripts/cache_models.sh once to make this fully offline."
    ollama pull "$OLLAMA_MODEL"
  fi
fi
green "[ok] Ollama serving ${OLLAMA_MODEL} on :${OLLAMA_PORT}."

# --------------------------------------------------------------------------- #
# 3b. Embedding model cache (read by the container for the index). Seed it once
#     if absent so it isn't re-downloaded on rebuilds. Must run BEFORE the
#     offline flags below, since seeding needs the network.
# --------------------------------------------------------------------------- #
HF_MODEL_DIR="$ROOT/model_cache/huggingface/hub/models--sentence-transformers--all-mpnet-base-v2"
if [ ! -d "$HF_MODEL_DIR" ]; then
  cyan "[+] Caching embedding model (all-mpnet-base-v2, first time only)..."
  yellow "    (needs internet once; reused offline forever after)"
  # Download on the host — see scripts/cache_models.sh for why not in-container.
  if ! python3 -c "import huggingface_hub" >/dev/null 2>&1; then
    pip3 install --user --quiet huggingface_hub
  fi
  HF_HOME="$ROOT/model_cache/huggingface" python3 -c \
    "from huggingface_hub import snapshot_download; snapshot_download('sentence-transformers/all-mpnet-base-v2')"
fi
green "[ok] Embedding model present in local cache."

# Read models ONLY from the local caches at runtime. This also avoids a
# huggingface_hub 1.x online-fetch bug in this image. Override with
# HF_HUB_OFFLINE=0 ./scripts/launch.sh if you intentionally want online fetches.
export HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}"
export TRANSFORMERS_OFFLINE="${TRANSFORMERS_OFFLINE:-1}"

# --------------------------------------------------------------------------- #
# 4. Build & launch the app stack
# --------------------------------------------------------------------------- #
cyan "[+] Building and starting the app (first build takes a few minutes)..."
docker compose up --build -d

# --------------------------------------------------------------------------- #
# 5. Wait until it answers, then open the browser
# --------------------------------------------------------------------------- #
cyan "[+] Waiting for the app to come online..."
tries=90
until curl -fsS -m 4 "$APP_URL/api/settings" >/dev/null 2>&1; do
  tries=$((tries - 1))
  [ "$tries" -le 0 ] && { red "[x] App did not respond. Inspect logs: docker compose logs"; exit 1; }
  sleep 2
done

green "=================================================="
green " TRACE Resume Search is running:  $APP_URL"
green "=================================================="
echo "Stop it later with:  docker compose down"
open "$APP_URL" >/dev/null 2>&1 || xdg-open "$APP_URL" >/dev/null 2>&1 || true
