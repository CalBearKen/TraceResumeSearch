#!/usr/bin/env bash
# Double-click this file in Finder to reset the resume index to a clean, empty
# state. Existing data is backed up to a timestamped folder (not deleted).
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "This resets the TRACE index to EMPTY (current data is backed up first)."
read -p "Continue? [y/N]: " answer
case "$answer" in
  [Yy]*) "$DIR/scripts/reset_index.sh" ;;
  *)     echo "Cancelled." ;;
esac
echo ""
echo "Press any key to close this window..."
read -n 1 -s
