#!/usr/bin/env bash
# Double-click this file in Finder to install dependencies (if needed) and
# launch the TRACE Resume Search app. It just calls scripts/launch.sh and keeps
# the window open so you can read the output.
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"$DIR/scripts/launch.sh"
code=$?
echo ""
echo "Press any key to close this window..."
read -n 1 -s
exit $code
