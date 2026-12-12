#!/usr/bin/env bash
# Install the split-banquet venv (tools: banquet)
# query-bandit
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="split-banquet"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
if [[ -d "$CODE_ROOT/query-bandit" ]]; then
  if [[ -f "$CODE_ROOT/query-bandit/requirements.txt" ]]; then
    pipx "$VENV" -r "$CODE_ROOT/query-bandit/requirements.txt" || true
  fi
  pipx "$VENV" -e "$CODE_ROOT/query-bandit" || true
fi
echo "DONE $NAME"
