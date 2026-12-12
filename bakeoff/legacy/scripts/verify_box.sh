#!/usr/bin/env bash
# On-box checks only: syntax, dry runs, and Hugging Face repo existence + file sizes.
# Does not download full weights and does not launch a pod.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
cd "$ROOT"
FAIL=0

echo "== syntax: bash =="
for f in download_weights.sh install_all.sh install/*.sh scripts/*.sh; do
  if ! bash -n "$f"; then
    echo "FAIL bash -n $f"
    FAIL=1
  else
    echo "OK  $f"
  fi
done

echo
echo "== syntax: python =="
python3 -m py_compile run_bakeoff.py scripts/download_weights.py tools/*.py
echo "OK  python compile"

echo
echo "== JSON manifest =="
python3 -c "import json; m=json.load(open('manifest.json')); print(len(m['tools']), 'tools,', m['unique_default_download_gb_measured'], 'GB unique measured weights')"

echo
echo "== download dry-run =="
python3 scripts/download_weights.py --dry-run --jobs 2 --model-root /tmp/bakeoff-dry-models --code-root /tmp/bakeoff-dry-code

echo
echo "== runner dry-run =="
python3 run_bakeoff.py --dry-run --songs /tmp/does-not-exist-yet.wav --out /tmp/bakeoff-dry-out --no-sync

echo
echo "== HF API existence + sizes =="
python3 "$ROOT/scripts/verify_hf_repos.py" || FAIL=1

echo
if [[ "$FAIL" -eq 0 ]]; then
  echo "All on-box checks passed."
else
  echo "Some checks failed."
fi
exit $FAIL
