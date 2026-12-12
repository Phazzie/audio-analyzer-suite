#!/usr/bin/env bash
# Install the listen-minicpm venv (tools: minicpm-o45)
# MiniCPM-o custom code
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="listen-minicpm"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
pipx "$VENV" transformers accelerate sentencepiece protobuf pillow
echo "DONE $NAME"
