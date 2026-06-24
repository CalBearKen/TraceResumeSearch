#!/usr/bin/env bash
#
# Reset the TRACE index to a CLEAN, EMPTY state (zero resumes indexed).
#
# Existing index data is *moved* to a timestamped backup directory rather than
# deleted, so the operation is reversible. The app rebuilds a fresh index
# automatically the first time you upload resumes.
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IDX="$ROOT/trace_idx"
TS="$(date +%Y%m%d-%H%M%S)"
BACKUP="$ROOT/trace_idx_backup_$TS"

cyan(){ printf "\033[0;36m%s\033[0m\n" "$1"; }
green(){ printf "\033[0;32m%s\033[0m\n" "$1"; }
yellow(){ printf "\033[0;33m%s\033[0m\n" "$1"; }

cyan "Stopping any running containers (to release open index file handles)..."
( cd "$ROOT" && docker compose down >/dev/null 2>&1 ) || true

mkdir -p "$IDX"

# Move every index artifact out of trace_idx EXCEPT the settings file, so the
# user's backend/model choice is preserved across a reset.
shopt -s nullglob dotglob
mkdir -p "$BACKUP"
moved=0
for entry in "$IDX"/*; do
  base="$(basename "$entry")"
  case "$base" in
    settings.json|.DS_Store) continue ;;
  esac
  mv "$entry" "$BACKUP"/
  moved=$((moved + 1))
done
shopt -u nullglob dotglob

if [ "$moved" -eq 0 ]; then
  rmdir "$BACKUP" 2>/dev/null || true
  green "Index was already clean — nothing to back up."
else
  green "Backed up $moved item(s) to: $BACKUP"
  yellow "  (delete that folder once you're sure you don't need the old index)"
fi

# Recreate the empty documents directory and ensure a settings file exists.
mkdir -p "$IDX/documents"
if [ ! -f "$IDX/settings.json" ]; then
  cat > "$IDX/settings.json" <<'JSON'
{
  "backend": "vllm",
  "vllm_url": "http://host.docker.internal:11434/v1",
  "vllm_model": "qwen2.5:3b"
}
JSON
  green "Wrote default trace_idx/settings.json (host Ollama backend)."
fi

green "Clean empty index ready at: $IDX"
green "Upload resumes in the app to build a fresh index."
