#!/usr/bin/env bash
# Install the mix-text2fx venv (tools: text2fx)
# Official Text2FX + Microsoft CLAP 2023 + dasp-pytorch
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="mix-text2fx"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
pipx "$VENV" dasp-pytorch msclap auraloss "git+https://github.com/descriptinc/audiotools"
if [[ -d "$CODE_ROOT/text2fx" ]]; then
  pipx "$VENV" -e "$CODE_ROOT/text2fx" || true
  [[ -f "$CODE_ROOT/text2fx/requirements.txt" ]] && pipx "$VENV" -r "$CODE_ROOT/text2fx/requirements.txt" || true
else
  pipx "$VENV" "git+https://github.com/anniejchu/text2fx.git" || true
fi
echo "DONE $NAME"
