#!/usr/bin/env bash
# Stage the TRACE uConsole OFFLINE payload onto the SD's boot partition.
# Run on the PC with the uConsole SD inserted; pass the FAT "system-boot" mount.
#
#   ./stage_sd.sh /e            # Git Bash drive path for the system-boot partition
#   ./stage_sd.sh /e --display  # also append the (risky) uConsole display lines
#
# Copies: benchmark payload -> <BOOT>/trace/, offline cloud-init -> <BOOT>/user-data,
# bumps instance-id so cloud-init fully re-runs, and (best-effort) appends the
# uConsole display lines to config.txt. Non-destructive: only writes these files.
set -euo pipefail
BOOT="${1:?usage: stage_sd.sh <BOOT_MOUNT e.g. /e>}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"      # rpi_provision/
UC="$REPO/uconsole"; CO="$REPO/onboarding/coarse"
DISPLAY_OPT=0; for a in "$@"; do [ "$a" = "--display" ] && DISPLAY_OPT=1; done
[ -d "$BOOT" ] || { echo "boot mount '$BOOT' not found — is the SD's system-boot partition mounted there?"; exit 1; }
[ -f "$BOOT/config.txt" ] || echo "  (note: no config.txt at $BOOT — is this the right partition?)"

echo "staging payload -> $BOOT/trace/"
mkdir -p "$BOOT/trace/uconsole" "$BOOT/trace/coarse" "$BOOT/trace/deploy"
cp -f "$UC"/*.py "$BOOT/trace/uconsole/"   # trace_console, trace_portal, build_collection, qdrant_corpus
cp -f "$CO/pi_coarse_server.py" "$CO/trace_index_builder.py" "$BOOT/trace/coarse/"
cp -f "$UC/deploy/." "$BOOT/trace/deploy/" 2>/dev/null || cp -f "$UC"/deploy/* "$BOOT/trace/deploy/"
# optional: SSH key for the non-default Pi-side build (host build needs nothing)
[ -f "$REPO/trace_pi_ed25519" ] && cp -f "$REPO/trace_pi_ed25519" "$BOOT/trace/uconsole/" || true

echo "installing offline cloud-init -> $BOOT/user-data + meta-data"
cp -f "$UC/cloud-init/user-data" "$BOOT/user-data"
IID="uconsole-trace-$(date +%s)"
printf 'instance-id: %s\nlocal-hostname: cm4-trace\n' "$IID" > "$BOOT/meta-data"
echo "  instance-id: $IID"

# normalize CRLF -> LF: repo files are CRLF (Windows), which breaks shebangs,
# systemd units, and cloud-init on Linux. Strip trailing CR from every text file.
echo "normalizing line endings to LF"
_lf() { tr -d '\r' < "$1" > "$1.lf" && mv -f "$1.lf" "$1"; }   # tr is reliable on Git Bash; sed -i is not
for f in $(find "$BOOT/trace" -type f) "$BOOT/user-data" "$BOOT/meta-data"; do _lf "$f"; done

if [ "$DISPLAY_OPT" = 1 ] && [ -f "$UC/display/config_txt_additions.txt" ] && [ -f "$BOOT/config.txt" ]; then
  if ! grep -q "TRACE-uconsole-display" "$BOOT/config.txt" 2>/dev/null; then
    echo "appending uConsole display lines to config.txt (--display; see DISPLAY_NOTES.md)"
    cat "$UC/display/config_txt_additions.txt" >> "$BOOT/config.txt"
  else
    echo "config.txt already has the TRACE display block — skipping"
  fi
else
  echo "(display: skipped — pass --display to append uConsole panel lines; needs ClockworkPi kernel)"
fi

echo "DONE. Safely eject the SD, insert into the uConsole, boot, then plug in the Pi Zero."
