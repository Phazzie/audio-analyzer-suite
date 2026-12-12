#!/usr/bin/env bash
# Install the measure-essentia venv (tools: essentia)
# essentia often needs its own install
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="measure-essentia"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
pipx "$VENV" essentia || pipx "$VENV" essentia-tensorflow || {
  echo "WARN: essentia pip install failed. The runner will skip essentia if the import fails."
}
pipx "$VENV" numpy soundfile || true
echo "DONE $NAME"
