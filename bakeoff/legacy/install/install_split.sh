#!/usr/bin/env bash
# Install the split venv (tools: bs-roformer, mel-roformer, karaoke, htdemucs-4, htdemucs-6)
# audio-separator[gpu] + demucs + shared torch
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="split"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
pipx "$VENV" "audio-separator[gpu]" demucs ffmpeg-python
echo "DONE $NAME"
