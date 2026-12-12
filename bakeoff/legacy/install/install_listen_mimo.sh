#!/usr/bin/env bash
# Install the listen-mimo venv (tools: mimo-audio)
# MiMo-Audio + tokenizer
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="listen-mimo"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
pipx "$VENV" transformers accelerate sentencepiece protobuf
if [[ -d "$CODE_ROOT/MiMo-Audio" ]]; then
  if [[ -f "$CODE_ROOT/MiMo-Audio/requirements.txt" ]]; then
    pipx "$VENV" -r "$CODE_ROOT/MiMo-Audio/requirements.txt" || true
  fi
  pipx "$VENV" -e "$CODE_ROOT/MiMo-Audio" || true
fi
echo "DONE $NAME"
