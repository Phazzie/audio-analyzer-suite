#!/usr/bin/env python3
"""Idempotent parallel weight + code downloader for the audio bake-off.

Target a data root (a mounted /runpod-volume if present, otherwise /workspace) so this can run
on a cheap CPU or cheap GPU pod. Re-run safely: existing complete files are skipped.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import data_root

MANIFEST = ROOT / "manifest.json"


def load_manifest():
    return json.loads(MANIFEST.read_text())


def which(cmd: str) -> str | None:
    return shutil.which(cmd)


def run(cmd, cwd=None, env=None, dry=False):
    printable = " ".join(cmd) if isinstance(cmd, list) else cmd
    print(f"+ {printable}", flush=True)
    if dry:
        return 0
    r = subprocess.run(cmd, cwd=cwd, env=env)
    return r.returncode


def ensure_hf_cli(dry: bool) -> str:
    """Prefer a uv-installed hf CLI; install into a bootstrap venv if needed."""
    existing = which("hf")
    if existing:
        return existing
    boot = Path(os.environ.get("BOOTSTRAP_VENV", data_root.path("venvs/bootstrap", "BOOTSTRAP_VENV")))
    hf_bin = boot / "bin" / "hf"
    if hf_bin.exists():
        return str(hf_bin)
    print("hf CLI not found; creating bootstrap venv with huggingface_hub[hf_transfer,cli]", flush=True)
    if dry:
        return "hf"
    uv = which("uv")
    if not uv:
        sys.exit("Need uv on PATH to bootstrap the hf CLI (or preinstall huggingface_hub).")
    boot.parent.mkdir(parents=True, exist_ok=True)
    subprocess.check_call([uv, "venv", "--python", "3.11", str(boot)])
    pip = str(boot / "bin" / "uv") if (boot / "bin" / "uv").exists() else None
    # use uv pip --python
    subprocess.check_call([uv, "pip", "install", "--python", str(boot / "bin" / "python"),
                           "huggingface_hub[hf_transfer,cli]", "hf_transfer", "gdown"])
    if not hf_bin.exists():
        # older package exposes huggingface-cli
        alt = boot / "bin" / "huggingface-cli"
        if alt.exists():
            return str(alt)
        sys.exit("Failed to install hf CLI")
    return str(hf_bin)


def file_ok(path: Path, expected_gb) -> bool:
    if not path.exists() or not path.is_file():
        return False
    if expected_gb is None:
        return path.stat().st_size > 0
    got = path.stat().st_size
    exp = float(expected_gb) * 1_000_000_000
    # accept within 2% or already complete
    return got >= exp * 0.98


def dir_has_weights(path: Path) -> bool:
    if not path.exists():
        return False
    for p in path.rglob("*"):
        if p.suffix.lower() in {".safetensors", ".bin", ".pt", ".pth", ".ckpt", ".th", ".onnx"} and p.stat().st_size > 1_000_000:
            return True
    return False


def curl_download(url: str, dest: Path, expected_gb, dry: bool) -> tuple[str, str]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if file_ok(dest, expected_gb):
        return "skip", f"already have {dest} ({dest.stat().st_size} bytes)"
    if dry:
        return "dry", f"curl -L {url} -> {dest}"
    tmp = dest.with_suffix(dest.suffix + ".part")
    cmd = ["curl", "-L", "--fail", "--retry", "5", "--retry-delay", "2",
           "-C", "-", "-o", str(tmp), url]
    # Some servers dislike -C - on first try; fall back
    env = os.environ.copy()
    r = subprocess.run(cmd, env=env)
    if r.returncode != 0 and tmp.exists():
        # resume failed, try fresh
        tmp.unlink(missing_ok=True)
        r = subprocess.run(["curl", "-L", "--fail", "--retry", "5", "-o", str(tmp), url])
    if r.returncode != 0:
        return "fail", f"curl failed rc={r.returncode} {url}"
    tmp.rename(dest)
    return "ok", f"wrote {dest} ({dest.stat().st_size} bytes)"


def hf_download(hf_bin: str, repo_id: str, dest: Path, exclude, include_only, dry: bool) -> tuple[str, str]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dir_has_weights(dest) and not os.environ.get("FORCE_HF_REDOWNLOAD"):
        return "skip", f"weights already present under {dest}"
    cmd = [hf_bin, "download", repo_id, "--local-dir", str(dest)]
    # huggingface-cli uses a different subcommand
    if Path(hf_bin).name == "huggingface-cli":
        cmd = [hf_bin, "download", repo_id, "--local-dir", str(dest)]
    if exclude:
        for pat in exclude:
            cmd.extend(["--exclude", pat])
    if include_only:
        for pat in include_only:
            cmd.extend(["--include", pat])
    env = os.environ.copy()
    env["HF_HUB_ENABLE_HF_TRANSFER"] = "1"
    if dry:
        return "dry", " ".join(cmd)
    r = subprocess.run(cmd, env=env)
    if r.returncode != 0:
        return "fail", f"hf download failed rc={r.returncode} {repo_id}"
    return "ok", f"downloaded {repo_id} -> {dest}"


def gdown_download(drive_id: str, dest: Path, dry: bool) -> tuple[str, str]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return "skip", f"already have {dest}"
    gdown = which("gdown")
    if not gdown:
        # try bootstrap venv
        boot = Path(os.environ.get("BOOTSTRAP_VENV", data_root.path("venvs/bootstrap", "BOOTSTRAP_VENV")))
        cand = boot / "bin" / "gdown"
        gdown = str(cand) if cand.exists() else None
    if dry:
        return "dry", f"gdown {drive_id} -> {dest}"
    if not gdown:
        return "fail", "gdown not installed (bootstrap venv should provide it)"
    r = subprocess.run([gdown, "--fuzzy", "-O", str(dest), f"https://drive.google.com/uc?id={drive_id}"])
    if r.returncode != 0:
        return "fail", f"gdown failed {drive_id}"
    return "ok", f"wrote {dest}"


def git_clone(url: str, dest: Path, dry: bool) -> tuple[str, str]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if (dest / ".git").exists():
        if dry:
            return "dry", f"git -C {dest} pull --ff-only (already cloned)"
        r = subprocess.run(["git", "-C", str(dest), "pull", "--ff-only"])
        if r.returncode != 0:
            # not fatal for an already-cloned repo
            return "skip", f"already cloned {dest} (pull failed, left as-is)"
        return "ok", f"updated {dest}"
    if dry:
        return "dry", f"git clone --depth 1 {url} {dest}"
    r = subprocess.run(["git", "clone", "--depth", "1", "--recurse-submodules", url, str(dest)])
    if r.returncode != 0:
        # retry without submodules
        r = subprocess.run(["git", "clone", "--depth", "1", url, str(dest)])
    if r.returncode != 0:
        return "fail", f"git clone failed {url}"
    return "ok", f"cloned {url} -> {dest}"


def main():
    ap = argparse.ArgumentParser(description="Download bake-off weights and code")
    ap.add_argument("--model-root", default=os.environ.get("MODEL_ROOT", data_root.path("models", "MODEL_ROOT")))
    ap.add_argument("--code-root", default=os.environ.get("CODE_ROOT", data_root.path("code", "CODE_ROOT")))
    ap.add_argument("--jobs", type=int, default=int(os.environ.get("DOWNLOAD_JOBS", "4")))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip-large", action="store_true",
                    help="Skip Step-Audio-R1, R1.1, and Voxtral (the three biggest downloads)")
    ap.add_argument("--skip-gated", action="store_true")
    ap.add_argument("--with-kimi-detokenizer", action="store_true")
    ap.add_argument("--skip-code", action="store_true")
    ap.add_argument("--only", nargs="*", help="Only these tool ids")
    args = ap.parse_args()

    manifest = load_manifest()
    model_root = Path(args.model_root)
    code_root = Path(args.code_root)
    if not args.dry_run:
        model_root.mkdir(parents=True, exist_ok=True)
        code_root.mkdir(parents=True, exist_ok=True)

    only = set(args.only or [])
    skip_large_ids = {"step-r1", "step-r11", "voxtral"}

    hf_bin = "hf"
    needs_hf = True
    if needs_hf:
        try:
            hf_bin = ensure_hf_cli(args.dry_run)
        except SystemExit as e:
            if args.dry_run:
                hf_bin = "hf"
                print(f"dry-run: would bootstrap hf CLI ({e})")
            else:
                raise

    jobs = []

    def want(tool) -> bool:
        if only and tool["id"] not in only:
            return False
        if args.skip_large and tool["id"] in skip_large_ids:
            return False
        if args.skip_gated and tool.get("gated"):
            return False
        return True

    for tool in manifest["tools"]:
        if not want(tool):
            continue
        for w in tool.get("weights") or []:
            if w.get("default_skip") and not args.with_kimi_detokenizer:
                continue
            # if include_only is the kimi detokenizer optional weight, already handled
            source = w.get("source")
            dest = model_root / w["dest"] if w.get("dest") else None
            if source == "hf" and w.get("repo_id"):
                jobs.append(("hf", tool["id"], w, dest))
            elif source in ("github_release", "http", "zenodo", "hf_space") and w.get("url"):
                jobs.append(("curl", tool["id"], w, dest))
            elif source == "gdown" and w.get("drive_id"):
                jobs.append(("gdown", tool["id"], w, dest))
            elif source == "git" and w.get("url"):
                # weights live inside a git clone — handled with code repos
                pass
            # first_run / unknown: nothing to pre-fetch

    if not args.skip_code:
        for repo in manifest["code_repos"]:
            jobs.append(("git", repo["id"], repo, code_root / repo["dest"]))

    print(f"Planning {len(jobs)} download jobs, {args.jobs} at a time, dry={args.dry_run}", flush=True)
    results = []

    def do(job):
        kind, tid, payload, dest = job
        try:
            if kind == "hf":
                status, msg = hf_download(
                    hf_bin, payload["repo_id"], dest,
                    payload.get("exclude") or [],
                    payload.get("include_only") or [],
                    args.dry_run,
                )
            elif kind == "curl":
                status, msg = curl_download(payload["url"], dest, payload.get("size_gb"), args.dry_run)
            elif kind == "gdown":
                status, msg = gdown_download(payload["drive_id"], dest, args.dry_run)
            elif kind == "git":
                status, msg = git_clone(payload["url"], dest, args.dry_run)
            else:
                status, msg = "fail", f"unknown kind {kind}"
        except Exception as e:
            status, msg = "fail", f"{type(e).__name__}: {e}"
        line = f"[{status}] {tid}: {msg}"
        print(line, flush=True)
        return {"kind": kind, "tool": tid, "status": status, "message": msg}

    # git and hf can run in parallel, cap jobs
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as ex:
        futs = [ex.submit(do, j) for j in jobs]
        for f in as_completed(futs):
            results.append(f.result())

    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print("Summary:", counts, flush=True)
    log = Path(args.model_root) / "download_log.json" if not args.dry_run else Path("/tmp/download_log_dry.json")
    if not args.dry_run:
        log = Path(args.model_root) / "download_log.json"
        log.parent.mkdir(parents=True, exist_ok=True)
    else:
        log = ROOT / "research" / "download_dry_run.json"
        log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(json.dumps({"counts": counts, "jobs": results}, indent=2))
    print(f"Wrote {log}")
    fails = [r for r in results if r["status"] == "fail"]
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
