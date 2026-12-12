#!/usr/bin/env bash
# Install the listen-nvidia venv (tools: music-flamingo, af-next, af3)
# recent transformers, shared across the three NVIDIA HF models
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="listen-nvidia"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
pipx "$VENV" "transformers>=4.51" accelerate sentencepiece protobuf pillow
echo "DONE $NAME"
