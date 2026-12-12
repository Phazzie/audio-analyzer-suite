#!/usr/bin/env bash
# Install the listen-kimi venv (tools: kimi-audio)
# Kimi-Audio custom code
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
NAME="listen-kimi"
VENV="$(make_venv "$NAME")"
echo "Installing $NAME into $VENV"
install_torch "$VENV"
pipx "$VENV" transformers accelerate sentencepiece protobuf
echo "DONE $NAME"
