#!/usr/bin/env bash
# TRACE dev container launcher (Git Bash / WSL / Linux / macOS).
#
#   ./docker/run.sh --build      # build then run
#   ./docker/run.sh              # run (image already built)
#   ./docker/run.sh --no-gui     # headless (no GTKWave)
#
# GUI: GTKWave needs an X server. On Windows use VcXsrv (DISPLAY=host.docker.internal:0.0).
# On Linux, X11 already works; on macOS use XQuartz. WSL/WSLg works out of the box.
set -euo pipefail
cd "$(dirname "$0")/.."   # repo root

BUILD=0; GUI=1
for a in "$@"; do
  case "$a" in
    --build) BUILD=1 ;;
    --no-gui) GUI=0 ;;
  esac
done

# --- Prune stale dev containers so they don't pile up ------------------------
# Removes exited run-containers and ones left over from OLDER image builds.
# Safety: only drop a container if its /work is host-backed (a bind mount). If it
# somehow isn't, rescue /work out before removing so no work is lost. Running
# sessions on the CURRENT image are reported (not killed).
cur_img="$(docker image inspect trace-dev:latest --format '{{.Id}}' 2>/dev/null || true)"
kept=0
while IFS='|' read -r n img state; do
  [ -z "$n" ] && continue
  if [ "$state" = "exited" ] || { [ "$img" != "trace-dev:latest" ] && [ "$img" != "$cur_img" ]; }; then
    work_type="$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/work"}}{{.Type}}{{end}}{{end}}' "$n" 2>/dev/null || true)"
    if [ "$work_type" != "bind" ]; then
      snap="${TMPDIR:-/tmp}/trace-dev-rescued/${n}-$(date +%Y%m%d-%H%M%S)"
      mkdir -p "$snap"
      docker cp "${n}:/work/." "$snap" 2>/dev/null || true
      echo "RESCUED /work from $n -> $snap (was not host-backed)"
    fi
    docker rm -f "$n" >/dev/null 2>&1 && echo "Pruned stale container: $n"
  elif [ "$state" = "running" ]; then
    kept=$((kept+1))
  fi
done < <(docker ps -a --filter "name=trace-dev" --format '{{.Names}}|{{.Image}}|{{.State}}' 2>/dev/null)
[ "$kept" -gt 0 ] && echo "Note: $kept other dev session(s) already running (close with 'exit')."

if [ "$GUI" = "1" ]; then
  export DISPLAY="${DISPLAY:-host.docker.internal:0.0}"
  echo "GUI enabled (DISPLAY=$DISPLAY). Ensure an X server is running."
else
  echo "Headless mode (no GUI / GTKWave)."
fi

if [ "$BUILD" = "1" ]; then
  echo "Building image (first build downloads OSS CAD Suite, ~15-20 min)..."
  docker compose build
fi

echo "Starting container -> /work (bash). Run 'claude' to start Claude Code."
docker compose run --rm dev
