#!/usr/bin/env bash
# Install the listen-voxtral venv (tools: voxtral)
# vLLM preferred, Transformers fallback
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="listen-voxtral"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
pipx "$VENV" "transformers>=4.51" accelerate mistral-common soundfile
# vLLM is preferred but can be picky about CUDA. Do not fail the venv if it cannot install.
pipx "$VENV" vllm || echo "WARN: vLLM install failed; listen_infer.py will fall back to Transformers for Voxtral."
echo "DONE $NAME"
