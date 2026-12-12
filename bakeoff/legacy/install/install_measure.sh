#!/usr/bin/env bash
# Install the measure venv (tools: beat-this, pyloudnorm, librosa, band-mask, checklist, bounce)
# CPU-friendly measuring tools
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="measure"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
# CPU-friendly measuring tools. Torch is still useful for beat_this.
install_torch "$VENV"
pipx "$VENV" "https://github.com/CPJKU/beat_this/archive/main.zip" pyloudnorm librosa soundfile numpy
echo "DONE $NAME"
