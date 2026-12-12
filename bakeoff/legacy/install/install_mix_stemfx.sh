#!/usr/bin/env bash
# Install the mix-stemfx venv (tools: stemfx)
# pip stemfx
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="mix-stemfx"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
pipx "$VENV" stemfx
echo "DONE $NAME"
