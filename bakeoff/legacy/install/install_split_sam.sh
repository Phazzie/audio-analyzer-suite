#!/usr/bin/env bash
# Install the split-sam venv (tools: sam-audio)
# facebookresearch/sam-audio
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="split-sam"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
if [[ -d "$CODE_ROOT/sam-audio" ]]; then
  pipx "$VENV" -e "$CODE_ROOT/sam-audio" || pipx "$VENV" "git+https://github.com/facebookresearch/sam-audio.git"
else
  pipx "$VENV" "git+https://github.com/facebookresearch/sam-audio.git"
fi
echo "DONE $NAME"
