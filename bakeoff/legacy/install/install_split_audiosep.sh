#!/usr/bin/env bash
# Install the split-audiosep venv (tools: audiosep)
# Audio-AGI/AudioSep
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="split-audiosep"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
if [[ -d "$CODE_ROOT/AudioSep" ]]; then
  if [[ -f "$CODE_ROOT/AudioSep/requirements.txt" ]]; then
    pipx "$VENV" -r "$CODE_ROOT/AudioSep/requirements.txt" || true
  fi
  pipx "$VENV" -e "$CODE_ROOT/AudioSep" || true
fi
echo "DONE $NAME"
