#!/usr/bin/env bash
# Install the measure-songformer venv (tools: songformer)
# SongFormer + helper weights
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="measure-songformer"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
if [[ -d "$CODE_ROOT/SongFormer" ]]; then
  if [[ -f "$CODE_ROOT/SongFormer/requirements.txt" ]]; then
    pipx "$VENV" -r "$CODE_ROOT/SongFormer/requirements.txt" || true
  fi
  pipx "$VENV" -e "$CODE_ROOT/SongFormer" || true
  if [[ -f "$CODE_ROOT/SongFormer/fetch_pretrained.py" ]]; then
    echo "SongFormer helper weights: run $VENV/bin/python $CODE_ROOT/SongFormer/fetch_pretrained.py after install."
  fi
fi
echo "DONE $NAME"
