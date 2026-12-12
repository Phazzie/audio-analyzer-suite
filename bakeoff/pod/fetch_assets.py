#!/usr/bin/env python3
"""fetch_assets.py - ON THE POD, lite venv python (huggingface_hub 2.6.0 + hf_xet). Downloads what THIS pod's tools need.
Order: git repos first (installs wait on them), then assets in the order the pod's tools run (first tool first),
3 downloads at a time. Per-item markers in state/assets/: <id>.ok | <id>.failed (reason inside) | <id>.skipped.
  git   : clone, checkout the pinned commit, submodules if listed; 3 tries
  url   : resumable (.part + Range), custom User-Agent, size checked against Content-Length; 3 tries
  hf    : snapshot_download(local_dir=dest, allow/ignore patterns, HF_TOKEN); 403/gated -> .failed with the licence URL
  hf_cache: same but into the HF cache (HF_HOME) for code that calls from_pretrained("<repo id>") itself
--only-code / --only-assets let tests run one half. --dry-run prints the plan and total GB."""
import argparse, json, os, shutil, subprocess, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BK = Path(os.environ.get("BK", "/workspace/bk")); ST = BK / "state"; MK = ST / "assets"
UA = "bakeoff-pod/2 (+audio bake-off asset fetch)"
lock = threading.Lock()


def log(m):
    line = time.strftime("%H:%M:%S ") + m
    print(line, flush=True)
    with lock, open(ST / "logs" / "fetch_assets.log", "a") as f: f.write(line + "\n")


def mark(i, kind, text=""):
    MK.mkdir(parents=True, exist_ok=True)
    for k in ("ok", "failed", "skipped"):
        p = MK / f"{i}.{k}"
        if p.exists() and k != kind: p.unlink()
    (MK / f"{i}.{kind}").write_text(text or time.strftime("%H:%M:%S"))


def resolve(dest, M):
    """'models:x' -> $BK/models/x, 'code:x' -> $BK/code/x (BK can be moved for the fake-pod test)."""
    for pre, root in M["dest_prefixes"].items():
        if dest.startswith(pre): return BK / Path(root).relative_to("/workspace/bk") / dest[len(pre):]
    raise ValueError(dest)


def git(name, spec, code_root):
    d = code_root / name
    for attempt in range(1, 4):
        try:
            if not (d / ".git").exists():
                shutil.rmtree(d, ignore_errors=True)
                subprocess.run(["git", "clone", "-q", spec["url"], str(d)], check=True, timeout=900)
            subprocess.run(["git", "-C", str(d), "checkout", "-q", spec["commit"]], check=True, timeout=120)
            if spec.get("submodules"):
                subprocess.run(["git", "-C", str(d), "submodule", "update", "--init", "--recursive", "-q"], check=True, timeout=900)
            head = subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            if head != spec["commit"]: raise RuntimeError(f"HEAD {head} != pinned {spec['commit']}")
            mark(f"code_{name}", "ok", head); log(f"code {name} @ {head[:8]} ok"); return True
        except Exception as e:
            log(f"code {name} try {attempt} failed: {e}"); time.sleep(5 * attempt)
    mark(f"code_{name}", "failed", "git clone/checkout failed 3 times; see fetch_assets.log"); return False


def fetch_url(a, dest):
    dest.parent.mkdir(parents=True, exist_ok=True); part = dest.with_name(dest.name + ".part")
    for attempt in range(1, 4):
        try:
            have = part.stat().st_size if part.exists() else 0
            h = {"User-Agent": UA}
            if have: h["Range"] = f"bytes={have}-"
            with urllib.request.urlopen(urllib.request.Request(a["url"], headers=h), timeout=120) as r:
                if have and r.status != 206: have = 0; part.unlink(missing_ok=True)
                total = int(r.headers.get("Content-Length") or 0) + have
                with open(part, "ab") as f:
                    while True:
                        b = r.read(1 << 20)
                        if not b: break
                        f.write(b)
            size = part.stat().st_size
            if total and size != total: raise RuntimeError(f"size {size} != expected {total}")
            if size == 0: raise RuntimeError("empty file")
            os.replace(part, dest); return f"{size} bytes"
        except Exception as e:
            log(f"{a['id']} try {attempt}: {e}"); time.sleep(5 * attempt)
    raise RuntimeError("download failed 3 times")


def fetch_hf(a, dest, M):
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import GatedRepoError, RepositoryNotFoundError
    tok = os.environ.get("HF_TOKEN") or None
    kw = dict(repo_id=a["repo_id"], allow_patterns=a.get("include"), ignore_patterns=a.get("exclude"), token=tok,
              revision=a.get("revision"), max_workers=8, user_agent=UA)
    if a.get("no_xet"):   # alias repo ids (e.g. "gpt2") 404 on the xet read-token endpoint: fetch this one over plain HTTP
        r = subprocess.run([sys.executable, "-c", "import json,sys,os;from huggingface_hub import snapshot_download as s;k=json.loads(sys.argv[1]);print(s(**k))",
                            json.dumps({k: v for k, v in kw.items() if k != "user_agent"} | ({"local_dir": str(dest)} if a["kind"] == "hf" else {}))],
                           env=dict(os.environ, HF_HUB_DISABLE_XET="1"), capture_output=True, text=True, timeout=1800)
        if r.returncode: raise RuntimeError(f"no-xet download failed: {r.stderr[-300:]}")
        return f"-> {r.stdout.strip()} (no xet)"
    for attempt in range(1, 4):
        try:
            p = snapshot_download(local_dir=str(dest), **kw) if a["kind"] == "hf" else snapshot_download(**kw)
            return f"-> {p}"
        except (GatedRepoError, RepositoryNotFoundError) as e:
            raise PermissionError(f"gated or not visible with this HF token: accept the licence at https://huggingface.co/{a['repo_id']} ({type(e).__name__})")
        except Exception as e:
            if "403" in str(e) or "401" in str(e):
                raise PermissionError(f"HTTP 401/403 for {a['repo_id']}: accept the licence at https://huggingface.co/{a['repo_id']}")
            log(f"{a['id']} try {attempt}: {e!r}"); time.sleep(10 * attempt)
    raise RuntimeError("hf download failed 3 times")


def do_asset(a, M):
    if (MK / f"{a['id']}.ok").exists(): return True
    t = time.time()
    try:
        if a["kind"] == "url": info = fetch_url(a, resolve(a["dest"], M))
        else: info = fetch_hf(a, resolve(a["dest"], M) if a["kind"] == "hf" else None, M)
        mark(a["id"], "ok", f"{info} in {time.time() - t:.0f}s"); log(f"asset {a['id']} ok ({time.time() - t:.0f}s)"); return True
    except PermissionError as e:
        mark(a["id"], "failed", str(e)); log(f"asset {a['id']} GATED: {e}"); return False
    except Exception as e:
        mark(a["id"], "failed", repr(e)); log(f"asset {a['id']} FAILED: {e!r}"); return False


def plan(M, P, pod):
    spec = next(p for p in P["pods"] if p["name"] == pod)
    sam = os.environ.get("SAM_ENABLED") == "1"
    stubs = set(filter(None, os.environ.get("BK_STUB_TOOLS", "").split(",")))   # fake-pod test only
    tools = [t for t in spec["tools"] if not (M["tools"][t].get("optional_env") == "SAM_ENABLED" and not sam) and t not in stubs]
    repos = []
    for v in spec["venvs"]:
        if not any(M["tools"][t]["venv"] == v for t in tools): continue
        repos += [r for r in M["venvs"][v].get("code", []) if r not in repos]
    for t in tools: repos += [r for r in M["tools"][t].get("code", []) if r not in repos]
    ids = []
    if spec.get("gpu_check") == "vllm": ids.append("opt-125m")
    for t in tools: ids += [i for i in M["tools"][t].get("assets", []) if i not in ids]
    by = {a["id"]: a for a in M["assets"]}
    return repos, [by[i] for i in ids]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--manifest", required=True); ap.add_argument("--pods", required=True)
    ap.add_argument("--pod", required=True); ap.add_argument("--only-code", action="store_true"); ap.add_argument("--only-assets", action="store_true")
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--parallel", type=int, default=3)
    a = ap.parse_args()
    M = json.loads(Path(a.manifest).read_text()); P = json.loads(Path(a.pods).read_text())
    (ST / "logs").mkdir(parents=True, exist_ok=True)
    repos, assets = plan(M, P, a.pod)
    gb = sum(x.get("size_gb") or 0 for x in assets)
    log(f"pod {a.pod}: {len(repos)} repos {repos}; {len(assets)} assets, about {gb:.1f} GB")
    if a.dry_run:
        for x in assets: print(f"  {x['id']:28s} {x['kind']:8s} {x.get('size_gb') or 0:7.3f} GB  {x.get('dest', 'HF cache')}")
        return
    code_root = BK / "code"; code_root.mkdir(parents=True, exist_ok=True)
    if not a.only_assets:
        for r in repos: git(r, M["code_repos"][r], code_root)
        (ST / "CODE_DONE").write_text(time.strftime("%H:%M:%S"))
    if not a.only_code:
        with ThreadPoolExecutor(a.parallel) as ex: res = list(ex.map(lambda x: do_asset(x, M), assets))
        bad = [x["id"] for x, ok in zip(assets, res) if not ok]
        (ST / "ASSETS_DONE").write_text(f"{len(assets) - len(bad)} ok, failed: {bad}")
        log(f"assets done; failed: {bad or 'none'}")


if __name__ == "__main__":
    main()
