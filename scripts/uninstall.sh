#!/usr/bin/env bash
# =============================================================================
#  Removes Bambino.
#
#  Your terminal goes back to exactly how it was. Nothing else on your computer
#  is touched -- anything Bambino installed with apt (VLC, ClamAV, whatever you
#  asked for) stays, because it is yours.
# =============================================================================

set -euo pipefail

DATA_DIR="${BAMBINO_DATA_DIR:-$HOME/.local/share/bambino}"
CONFIG_DIR="${BAMBINO_CONFIG_DIR:-$HOME/.config/bambino}"
BIN_FILE="$HOME/.local/bin/bambino"
RC_FILE="$HOME/.bashrc"

echo
echo "This will remove:"
echo "  $DATA_DIR      (the model, about 3.3GB, the Python environment,"
echo "                              and the two small files Bambino wrote)"
echo "  $CONFIG_DIR    (your settings and safety rules)"
echo "  $BIN_FILE"
echo "  the Bambino block in $RC_FILE"
echo
read -r -p "Go ahead? [y/N] " answer
case "$answer" in
  y|Y|yes|YES) ;;
  *) echo "Left alone."; exit 0 ;;
esac

if [ -f "$RC_FILE" ]; then
  sed -i '/# >>> bambino >>>/,/# <<< bambino <<</d' "$RC_FILE"
  echo "removed the terminal hook from $RC_FILE"
fi

rm -f "$BIN_FILE"
rm -rf "$DATA_DIR" "$CONFIG_DIR"

echo
echo "Bambino is gone. Open a new terminal and it will be your ordinary shell again."
echo
