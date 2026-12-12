#!/usr/bin/env bash
# Install the mix-megami venv (tools: megami)
# SonyResearch MEGAMI
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="mix-megami"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
if [[ -d "$CODE_ROOT/MEGAMI" ]]; then
  pipx "$VENV" -e "$CODE_ROOT/MEGAMI" || true
  [[ -f "$CODE_ROOT/MEGAMI/requirements.txt" ]] && pipx "$VENV" -r "$CODE_ROOT/MEGAMI/requirements.txt" || true
fi
echo "DONE $NAME"
