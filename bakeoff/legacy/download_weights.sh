#!/usr/bin/env bash
# Download bake-off weight sets in parallel onto a network volume or local disk.
# Idempotent. Safe to re-run. Does not launch a pod.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/data_root.sh
source "$HERE/scripts/data_root.sh"
export HF_HUB_ENABLE_HF_TRANSFER=1
export HF_HUB_DISABLE_TELEMETRY=1
exec python3 "$HERE/scripts/download_weights.py" "$@"
