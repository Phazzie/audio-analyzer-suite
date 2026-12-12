#!/usr/bin/env bash
# Run only this pod's tools on the given songs, then optionally sync off.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
POD_ID="${1:?usage: run_pod.sh <pod-id> --songs <files...> [--sync-dest dest]}"
shift
TOOLS="$(python3 -c "import json,sys; p=json.load(open('$HERE/pods.json')); d=next(x for x in p['pods'] if x['id']==sys.argv[1]); print(' '.join(d['tools']))" "$POD_ID")"
echo "Pod $POD_ID tools: $TOOLS"
exec python3 "$ROOT/run_bakeoff.py" --only $TOOLS "$@"
