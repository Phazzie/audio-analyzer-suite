#!/usr/bin/env bash
# Install the listen-gemma venv (tools: gemma4)
# needs a new-enough transformers for Gemma 4
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="listen-gemma"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
pipx "$VENV" "transformers>=4.56" accelerate sentencepiece protobuf pillow
echo "DONE $NAME"
