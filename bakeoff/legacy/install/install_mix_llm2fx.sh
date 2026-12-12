#!/usr/bin/env bash
# Install the mix-llm2fx venv (tools: llm2fx)
# needs a language model in the loop
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="mix-llm2fx"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
if [[ -d "$CODE_ROOT/LLM2Fx" ]]; then
  pipx "$VENV" -e "$CODE_ROOT/LLM2Fx" || true
  [[ -f "$CODE_ROOT/LLM2Fx/requirements.txt" ]] && pipx "$VENV" -r "$CODE_ROOT/LLM2Fx/requirements.txt" || true
fi
echo "DONE $NAME"
