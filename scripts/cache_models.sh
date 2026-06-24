#!/usr/bin/env bash
#
# Pre-download BOTH models into a local cache so the app can run offline.
#
#   1. Embedding model  sentence-transformers/all-mpnet-base-v2  (~420 MB)
#      -> model_cache/huggingface  (bind-mounted into the container's HF cache)
#   2. LLM              Ollama qwen2.5:3b                        (~1.9 GB)
#      -> model_cache/ollama       (a portable copy of the host Ollama blobs)
#
# Run this ONCE while you have internet. Afterward, `scripts/launch.sh` restores
# the LLM from the local copy instead of pulling, and the embedding model is read
# straight from the mounted cache. Set OFFLINE_ENFORCE=1 to also verify nothing
# tries to reach the network.
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

MODEL="qwen2.5:3b"
HF_CACHE="$ROOT/model_cache/huggingface"
OLLAMA_CACHE="$ROOT/model_cache/ollama"
OLLAMA_SRC="${OLLAMA_MODELS:-$HOME/.ollama/models}"

cyan(){ printf "\033[0;36m%s\033[0m\n" "$1"; }
green(){ printf "\033[0;32m%s\033[0m\n" "$1"; }
yellow(){ printf "\033[0;33m%s\033[0m\n" "$1"; }
red(){ printf "\033[0;31m%s\033[0m\n" "$1"; }

mkdir -p "$HF_CACHE" "$OLLAMA_CACHE"

# --------------------------------------------------------------------------- #
# 1. Embedding model -> model_cache/huggingface (downloaded inside the container
#    so the files/layout match exactly what the app will load at runtime).
# --------------------------------------------------------------------------- #
cyan "[1/2] Caching embedding model (all-mpnet-base-v2) into model_cache/huggingface ..."
# Download on the HOST (its network + stable huggingface_hub are reliable) rather
# than inside the container, whose huggingface_hub 1.x httpx/Xet stack fails with
# "client has been closed" / IPv6 "network unreachable". The on-disk HF cache
# layout is identical, so the container reads these files at runtime unchanged.
if ! python3 -c "import huggingface_hub" >/dev/null 2>&1; then
  yellow "    Installing huggingface_hub on host (one-time)..."
  pip3 install --user --quiet huggingface_hub
fi
HF_HOME="$HF_CACHE" python3 -c "
from huggingface_hub import snapshot_download
snapshot_download('sentence-transformers/all-mpnet-base-v2')
print('embedding model cached OK')
"
green "[ok] Embedding model cached under model_cache/huggingface."

# --------------------------------------------------------------------------- #
# 2. LLM -> model_cache/ollama (portable copy of the manifest + referenced blobs)
# --------------------------------------------------------------------------- #
cyan "[2/2] Caching LLM ($MODEL) into model_cache/ollama ..."
if ! command -v ollama >/dev/null 2>&1; then
  yellow "[!] Ollama not installed on host — skipping LLM export."
  yellow "    Install Ollama and re-run to make the LLM available offline."
  exit 0
fi
if ! ollama list 2>/dev/null | grep -q "${MODEL%%:*}"; then
  cyan "    Pulling $MODEL on the host first..."
  ollama pull "$MODEL"
fi

NAME="${MODEL%%:*}"; TAG="${MODEL##*:}"
MANIFEST="$OLLAMA_SRC/manifests/registry.ollama.ai/library/$NAME/$TAG"
if [ ! -f "$MANIFEST" ]; then
  red "[x] Could not find Ollama manifest at $MANIFEST"
  exit 1
fi
mkdir -p "$OLLAMA_CACHE/manifests/registry.ollama.ai/library/$NAME" "$OLLAMA_CACHE/blobs"
cp -f "$MANIFEST" "$OLLAMA_CACHE/manifests/registry.ollama.ai/library/$NAME/$TAG"

python3 - "$MANIFEST" "$OLLAMA_SRC/blobs" "$OLLAMA_CACHE/blobs" <<'PY'
import json, os, shutil, sys
manifest, blob_src, blob_dst = sys.argv[1], sys.argv[2], sys.argv[3]
m = json.load(open(manifest))
digests = [m["config"]["digest"]] + [l["digest"] for l in m.get("layers", [])]
copied = 0
for d in digests:
    fn = d.replace(":", "-")                 # sha256:xxx -> sha256-xxx
    src, dst = os.path.join(blob_src, fn), os.path.join(blob_dst, fn)
    if os.path.exists(src) and not os.path.exists(dst):
        shutil.copy2(src, dst); copied += 1
print(f"copied {copied} blob(s)")
PY
green "[ok] LLM cached under model_cache/ollama."

green "=================================================="
green " Models cached locally. The app can now run offline."
green " Launch fully offline with:  HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 ./scripts/launch.sh"
green "=================================================="
