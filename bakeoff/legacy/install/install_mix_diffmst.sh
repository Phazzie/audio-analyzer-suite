#!/usr/bin/env bash
# Install the mix-diffmst venv (tools: diff-mst)
# Diff-MST
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="mix-diffmst"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
if [[ -d "$CODE_ROOT/Diff-MST" ]]; then
  pipx "$VENV" -e "$CODE_ROOT/Diff-MST" || true
  [[ -f "$CODE_ROOT/Diff-MST/requirements.txt" ]] && pipx "$VENV" -r "$CODE_ROOT/Diff-MST/requirements.txt" || true
fi
echo "DONE $NAME"
