# TRACE dev container launcher (Windows / PowerShell).
#
#   .\docker\run.ps1 -Build      # build the image, then drop into the container
#   .\docker\run.ps1             # just run (image already built)
#   .\docker\run.ps1 -NoGui      # run without wiring DISPLAY (headless loop only)
#
# GUI note: GTKWave windows render on your Windows desktop via an X server.
# Install + launch VcXsrv (XLaunch -> Multiple windows -> Start no client ->
# CHECK "Disable access control") before running, or pass -NoGui.

param(
  [switch]$Build,
  [switch]$NoGui
)
$ErrorActionPreference = "Stop"

# Run from the repo root (compose file lives there).
Set-Location (Split-Path $PSScriptRoot -Parent)

# --- Prune stale dev containers so they don't pile up ------------------------
# Removes exited run-containers and ones left over from OLDER image builds.
# Running sessions on the CURRENT image are reported (not killed) — you may have
# a second one open on purpose.
$curImg = (docker image inspect trace-dev:latest --format '{{.Id}}' 2>$null)
$kept = 0
foreach ($l in (docker ps -a --filter "name=trace-dev" --format '{{.Names}}|{{.Image}}|{{.State}}' 2>$null)) {
  if (-not $l) { continue }
  $n, $img, $state = $l -split '\|'
  if ($state -eq 'exited' -or ($img -ne 'trace-dev:latest' -and $img -ne $curImg)) {
    # Safety: only safe to drop if /work is host-backed (a bind mount). If it
    # somehow isn't, rescue /work out before removing so no work is lost.
    $workType = (docker inspect -f '{{range .Mounts}}{{if eq .Destination "/work"}}{{.Type}}{{end}}{{end}}' $n 2>$null)
    if ($workType -ne 'bind') {
      $snap = Join-Path $env:TEMP ("trace-dev-rescued\" + $n + "-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
      New-Item -ItemType Directory -Force -Path $snap | Out-Null
      docker cp "${n}:/work/." $snap 2>$null
      Write-Host "RESCUED /work from $n -> $snap (was not host-backed)" -ForegroundColor Yellow
    }
    docker rm -f $n | Out-Null
    Write-Host "Pruned stale container: $n" -ForegroundColor DarkGray
  } elseif ($state -eq 'running') {
    $kept++
  }
}
if ($kept -gt 0) {
  Write-Host "Note: $kept other dev session(s) already running. Close with 'exit' or: docker ps --filter name=trace-dev" -ForegroundColor Yellow
}

if (-not $NoGui) {
  $env:DISPLAY = "host.docker.internal:0.0"
  Write-Host "GUI enabled (DISPLAY=$($env:DISPLAY)). Ensure VcXsrv is running with access control disabled." -ForegroundColor Cyan
} else {
  Write-Host "Headless mode (no GUI / GTKWave)." -ForegroundColor Yellow
}

if ($Build) {
  Write-Host "Building image (first build downloads OSS CAD Suite, ~15-20 min)..." -ForegroundColor Cyan
  docker compose build
}

Write-Host "Starting container -> /work (bash). Run 'claude' to start Claude Code." -ForegroundColor Green
docker compose run --rm dev
