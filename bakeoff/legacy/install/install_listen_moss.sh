#!/usr/bin/env bash
# Install the listen-moss venv (tools: moss-music, moss-audio)
# OpenMOSS stack
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="listen-moss"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
pipx "$VENV" transformers accelerate sentencepiece protobuf
if [[ -d "$CODE_ROOT/MOSS-Audio" ]]; then
  pipx "$VENV" -e "$CODE_ROOT/MOSS-Audio" || true
fi
if [[ -d "$CODE_ROOT/MOSS-Music" ]]; then
  pipx "$VENV" -e "$CODE_ROOT/MOSS-Music" || true
fi
echo "DONE $NAME"
