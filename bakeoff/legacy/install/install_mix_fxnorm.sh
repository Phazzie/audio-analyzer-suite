#!/usr/bin/env bash
# Install the mix-fxnorm venv (tools: fxnorm)
# older Sony repo, isolated deps
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="mix-fxnorm"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
pipx "$VENV" git+https://github.com/csteinmetz1/pymixconsole git+https://github.com/csteinmetz1/pyloudnorm || true
pipx "$VENV" git+https://github.com/aubio/aubio || pipx "$VENV" aubio || echo "WARN: aubio failed"
if [[ -d "$CODE_ROOT/FxNorm-automix" ]]; then
  pipx "$VENV" -e "$CODE_ROOT/FxNorm-automix" || pipx "$VENV" -r "$CODE_ROOT/FxNorm-automix/requirements.txt" || true
fi
echo "DONE $NAME"
