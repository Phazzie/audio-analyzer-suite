#!/usr/bin/env bash
# Install the listen-step2 venv (tools: step-mini)
# PIN transformers==4.49.0
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="listen-step2"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
# Official Step-Audio-2 pin. Keep this venv isolated.
pipx "$VENV" "transformers==4.49.0" torchaudio librosa onnxruntime s3tokenizer diffusers hyperpyyaml accelerate
if [[ -d "$CODE_ROOT/Step-Audio2" ]]; then
  if [[ -f "$CODE_ROOT/Step-Audio2/requirements.txt" ]]; then
    pipx "$VENV" -r "$CODE_ROOT/Step-Audio2/requirements.txt" || true
  fi
  pipx "$VENV" -e "$CODE_ROOT/Step-Audio2" || true
fi
echo "DONE $NAME"
