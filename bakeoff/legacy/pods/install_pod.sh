#!/usr/bin/env bash
# Install only the virtual environments needed for one pod id (from pods/pods.json).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
POD_ID="${1:?usage: install_pod.sh <pod-id>}"
python3 - << PY
import json, os, subprocess, sys
from pathlib import Path
root = Path("$ROOT")
pod_id = "$POD_ID"
pods = json.loads((root / "pods" / "pods.json").read_text())
man = json.loads((root / "manifest.json").read_text())
pod = next((p for p in pods["pods"] if p["id"] == pod_id), None)
if not pod:
    sys.exit(f"unknown pod {pod_id}")
tool_ids = set(pod["tools"])
venvs = []
for v in man["venvs"]:
    if any(t in tool_ids for t in v["tools"]):
        venvs.append(v["name"])
# unique, stable order
seen=set(); names=[]
for n in venvs:
    if n not in seen:
        seen.add(n); names.append(n)
print("Installing venvs for", pod_id, ":", ", ".join(names))
for name in names:
    script = root / "install" / f"install_{name.replace('-', '_')}.sh"
    if not script.exists():
        print("MISSING", script)
        continue
    print("===", script.name)
    subprocess.check_call(["bash", str(script)])
print("DONE", pod_id)
PY
