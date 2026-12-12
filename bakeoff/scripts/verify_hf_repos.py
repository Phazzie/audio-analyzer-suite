#!/usr/bin/env python3
"""Confirm every Hugging Face repo in the manifest exists and print measured sizes.

Uses the HF API (not a full download). Needs HF_TOKEN for gated repos.
"""
from __future__ import annotations

import json
import os
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
manifest = json.loads((ROOT / "manifest.json").read_text())
token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")
ctx = ssl.create_default_context()

WEIGHT_SUFFIX = (".safetensors", ".bin", ".pt", ".pth", ".ckpt", ".th", ".onnx", ".params", ".dump")


def api(path: str):
    url = "https://huggingface.co/api/" + path
    headers = {"User-Agent": "audio-bakeoff-verify/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30, context=ctx) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception as e:
        return 0, {"error": str(e)}


def tree_size(repo: str):
    status, data = api(f"models/{repo}/tree/main?recursive=true&expand=true")
    if status != 200 or not isinstance(data, list):
        return status, None
    total = 0
    weights = 0
    files = 0
    for it in data:
        if it.get("type") == "file":
            files += 1
            sz = it.get("size") or 0
            total += sz
            name = (it.get("path") or "").lower()
            if name.endswith(WEIGHT_SUFFIX):
                weights += sz
    return 200, {"files": files, "total_gb": round(total / 1e9, 3), "weight_gb": round(weights / 1e9, 3)}


def main():
    repos = []
    for t in manifest["tools"]:
        if t.get("hf_id"):
            repos.append(t["hf_id"])
        for w in t.get("weights") or []:
            if w.get("repo_id"):
                repos.append(w["repo_id"])
    # unique, preserve order
    seen = set()
    uniq = []
    for r in repos:
        if r and r not in seen:
            seen.add(r)
            uniq.append(r)

    rows = []
    fail = 0
    print(f"{'repo':<48} {'http':>4} {'total_GB':>10} {'weight_GB':>10}  notes")
    for repo in uniq:
        st, info = api(f"models/{repo}")
        note = ""
        if st != 200:
            note = "MISSING_OR_FORBIDDEN"
            fail += 1
            print(f"{repo:<48} {st:>4} {'':>10} {'':>10}  {note}")
            rows.append({"repo": repo, "status": st, "ok": False})
            continue
        gated = info.get("gated")
        if gated:
            note = f"gated={gated}"
        st2, sizes = tree_size(repo)
        if sizes:
            print(f"{repo:<48} {st:>4} {sizes['total_gb']:>10.3f} {sizes['weight_gb']:>10.3f}  {note}")
            rows.append({"repo": repo, "status": st, "ok": True, **sizes, "gated": gated})
        else:
            print(f"{repo:<48} {st:>4} {'?':>10} {'?':>10}  tree={st2} {note}")
            rows.append({"repo": repo, "status": st, "ok": True, "tree_status": st2, "gated": gated})
    out = ROOT / "research" / "hf_verify.json"
    out.write_text(json.dumps(rows, indent=2))
    print(f"\nWrote {out}. {len(uniq)} repos, {fail} failures.")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
