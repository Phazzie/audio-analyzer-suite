#!/usr/bin/env bash
# Install the measure-allin1 venv (tools: allin1)
# isolated because NATTEN/madmom can fight other packages
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="measure-allin1"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
pipx "$VENV" git+https://github.com/CPJKU/madmom || true
# NATTEN is the awkward bit. Try a wheel first; do not fail the whole install script if it is missing —
# the runner will record a clear error if allin1 cannot import it.
pipx "$VENV" natten || echo "WARN: NATTEN wheel not found; allin1 may fail until NATTEN is built."
pipx "$VENV" allin1
echo "DONE $NAME"
