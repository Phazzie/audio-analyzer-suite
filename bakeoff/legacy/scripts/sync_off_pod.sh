#!/usr/bin/env bash
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=data_root.sh
source "$HERE/data_root.sh"
# Copy bake-off outputs off the pod. Default is rsync or runpodctl back to the box.
# Does not launch a pod. Does not spend money.
set -euo pipefail
OUT="${OUT_ROOT}"
DEST="${SYNC_DEST:-}"
GDRIVE=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --out) OUT="$2"; shift 2 ;;
    --dest) DEST="$2"; shift 2 ;;
    --gdrive) GDRIVE=1; shift ;;
    *) echo "Unknown arg $1"; exit 2 ;;
  esac
done

if [[ ! -d "$OUT" ]]; then
  echo "No output directory at $OUT"
  exit 1
fi

# Prefer runpodctl if a dest was not given and runpodctl is present.
if [[ -z "$DEST" ]]; then
  if command -v runpodctl >/dev/null 2>&1; then
    echo "Sending $OUT with runpodctl (you will need to runpodctl receive on the box)"
    # runpodctl send prints a receive code. Keep the log.
    runpodctl send "$OUT"
  else
    echo "No --dest and no runpodctl. Set SYNC_DEST (for example user@box:/workspace/audio-bakeoff/results) or install runpodctl."
    echo "Outputs remain at $OUT"
  fi
else
  mkdir -p "$(dirname "$DEST")" 2>/dev/null || true
  if command -v rsync >/dev/null 2>&1; then
    echo "rsync -avP $OUT/ $DEST/"
    rsync -avP "$OUT/" "$DEST/"
  else
    echo "rsync not found; falling back to tar copy"
    tar -C "$(dirname "$OUT")" -cf - "$(basename "$OUT")" | tar -C "$DEST" -xf -
  fi
fi

if [[ "$GDRIVE" == 1 ]]; then
  HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  bash "$HERE/upload_gdrive.sh" --out "$OUT"
fi
