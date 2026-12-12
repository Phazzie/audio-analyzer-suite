#!/usr/bin/env bash
# Install the split-scnet venv (tools: scnet)
# official SCNet repo
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="split-scnet"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
if [[ -d "$CODE_ROOT/SCNet" ]]; then
  pipx "$VENV" -e "$CODE_ROOT/SCNet" || pipx "$VENV" -r "$CODE_ROOT/SCNet/requirements.txt" || true
fi
pipx "$VENV" gdown
echo "DONE $NAME"
