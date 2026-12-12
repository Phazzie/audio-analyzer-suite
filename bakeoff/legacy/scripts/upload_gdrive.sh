#!/usr/bin/env bash
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=data_root.sh
source "$HERE/data_root.sh"
# Upload bake-off outputs to Google Drive.
# Preferred path: rclone, if a remote is already configured.
# This script never creates a Drive credential on its own and never spends money.
set -euo pipefail
OUT="${OUT_ROOT}"
REMOTE="${RCLONE_REMOTE:-}"
FOLDER="${GDRIVE_FOLDER:-audio-bakeoff}"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --out) OUT="$2"; shift 2 ;;
    --remote) REMOTE="$2"; shift 2 ;;
    --folder) FOLDER="$2"; shift 2 ;;
    *) echo "Unknown arg $1"; exit 2 ;;
  esac
done

if [[ ! -d "$OUT" ]]; then
  echo "No output directory at $OUT"
  exit 1
fi

if command -v rclone >/dev/null 2>&1; then
  if [[ -z "$REMOTE" ]]; then
    # Use the first configured rclone remote if the user did not name one.
    REMOTE="$(rclone listremotes 2>/dev/null | head -n1 | tr -d ':')"
  fi
  if [[ -n "$REMOTE" ]]; then
    echo "rclone copy $OUT ${REMOTE}:${FOLDER}/"
    rclone copy "$OUT" "${REMOTE}:${FOLDER}/" --progress
    echo "Uploaded to ${REMOTE}:${FOLDER}/"
    exit 0
  fi
fi

if [[ -n "${GOOGLE_APPLICATION_CREDENTIALS:-}" ]] && command -v python3 >/dev/null 2>&1; then
  echo "rclone is not configured; looking for a Google service account is not implemented here on purpose."
  echo "Use rclone, or rsync back to the box and upload from there with the Drive connector."
  exit 2
fi

cat <<EOF
No Google Drive uploader is configured on this machine.

Do one of the following:
  1. Install and configure rclone (rclone config) and rerun with
     RCLONE_REMOTE=your-drive-remote bash scripts/upload_gdrive.sh --out $OUT
  2. rsync/runpodctl the folder back to the box, then upload from the box
     with the Google Drive connection already set up there.

Nothing was uploaded.
EOF
exit 2
