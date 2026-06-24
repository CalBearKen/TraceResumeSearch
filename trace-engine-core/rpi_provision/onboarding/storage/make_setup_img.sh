#!/bin/bash
# Build the FAT mass-storage "setup drive" image that auto-mounts on any OS.
# Contains START-HERE.html (+ autorun.inf for Windows). Uses mtools (no loop mount needed).
set -e
IMG=${1:-/opt/trace/setup_disk.img}
SRC=$(dirname "$0")
SIZE_MB=8

dd if=/dev/zero of="$IMG" bs=1M count=$SIZE_MB status=none
mkfs.vfat -n TRACE-SETUP "$IMG" >/dev/null

# autorun.inf (Windows; modern Windows ignores autorun for drives but harmless + names the volume)
TMP=$(mktemp -d)
cat > "$TMP/autorun.inf" <<'EOF'
[autorun]
label=TRACE Setup
icon=START-HERE.html
EOF
cp "$SRC/START-HERE.html" "$TMP/START-HERE.html"
mcopy -i "$IMG" "$TMP/START-HERE.html" ::/START-HERE.html
mcopy -i "$IMG" "$TMP/autorun.inf"     ::/autorun.inf
rm -rf "$TMP"
echo "built $IMG ($SIZE_MB MB, FAT, label TRACE-SETUP):"
mdir -i "$IMG" :: 2>/dev/null || true
