#!/usr/bin/env bash
# Install the listen-step-r1 venv (tools: step-r1, step-r11)
# Step-Audio-R1 custom code
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="listen-step-r1"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
pipx "$VENV" transformers accelerate sentencepiece protobuf
if [[ -d "$CODE_ROOT/Step-Audio-R1" ]]; then
  if [[ -f "$CODE_ROOT/Step-Audio-R1/requirements.txt" ]]; then
    pipx "$VENV" -r "$CODE_ROOT/Step-Audio-R1/requirements.txt" || true
  fi
  pipx "$VENV" -e "$CODE_ROOT/Step-Audio-R1" || true
fi
echo "DONE $NAME"
