#!/usr/bin/env bash
# Install the mix-dasp venv (tools: dasp, st-ito)
# same author, shared stack
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="mix-dasp"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
if [[ -d "$CODE_ROOT/dasp-pytorch" ]]; then
  pipx "$VENV" -e "$CODE_ROOT/dasp-pytorch" || true
else
  pipx "$VENV" git+https://github.com/csteinmetz1/dasp-pytorch.git
fi
if [[ -d "$CODE_ROOT/st-ito" ]]; then
  pipx "$VENV" -e "$CODE_ROOT/st-ito" || true
else
  pipx "$VENV" git+https://github.com/csteinmetz1/st-ito.git || true
fi
echo "DONE $NAME"
