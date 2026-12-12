#!/usr/bin/env python3
"""Run every bake-off tool on each song.

Light tools run in parallel. Large listening models run one at a time so they
can fit a smaller card. Writes out/<song>/<tool>/ and results.csv.
Does not launch a pod or spend money.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
import data_root
MANIFEST = json.loads((HERE / "manifest.json").read_text())
TOOL_BY_ID = {t["id"]: t for t in MANIFEST["tools"]}
VENV_FOR = {}
for v in MANIFEST["venvs"]:
    for tid in v["tools"]:
        VENV_FOR[tid] = v["name"]


def song_stem(path: Path) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", path.stem)[:80] or "song"


def nvidia_peak_sampler(stop: threading.Event, holder: dict, interval=0.5):
    holder["peak_mb"] = 0.0
    holder["samples"] = 0
    while not stop.is_set():
        try:
            r = subprocess.run(
                ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=5,
            )
            if r.returncode == 0:
                vals = []
                for line in r.stdout.strip().splitlines():
                    line = line.strip()
                    if line:
                        vals.append(float(line))
                if vals:
                    used = max(vals)
                    holder["peak_mb"] = max(holder["peak_mb"], used)
                    holder["samples"] += 1
        except Exception:
            pass
        stop.wait(interval)


def run_cmd(cmd, env, cwd, log_path: Path, timeout=None):
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w") as log:
        log.write(f"$ {cmd}\n")
        log.flush()
        proc = subprocess.Popen(
            cmd, shell=True, stdout=log, stderr=subprocess.STDOUT, env=env, cwd=cwd,
            start_new_session=True,
        )
        try:
            rc = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
            rc = 124
        return rc


def list_outputs(out_dir: Path) -> str:
    if not out_dir.exists():
        return ""
    paths = []
    for p in sorted(out_dir.rglob("*")):
        if p.is_file() and p.name not in {"stdout.log"} and p.suffix != ".part":
            paths.append(str(p))
    return "|".join(paths)


def expand(cmd: str, mapping: dict) -> str:
    for k, v in mapping.items():
        cmd = cmd.replace(f"${k}", str(v))
        cmd = cmd.replace(f"${{{k}}}", str(v))
    return cmd


def tool_command(tool, paths, venv_root: Path) -> str:
    """Return a concrete shell command for one tool."""
    tid = tool["id"]
    venv_name = tool.get("venv") or VENV_FOR.get(tid)
    venv = (venv_root / venv_name) if venv_name else None
    venv_bin = str(venv) if venv else ""
    mapping = {
        "SONG": paths["song"],
        "OUT": paths["out"],
        "MODEL_ROOT": paths["model_root"],
        "CODE_ROOT": paths["code_root"],
        "VENV": venv_bin,
        "REF": paths.get("ref") or "",
        "SONG_DIR": paths["song_dir"],
        "SONG_OUT": paths["song_out"],
    }
    wrapper = HERE / "tools" / f"run_{tid.replace('-', '_')}.py"
    generic = HERE / "tools" / "listen_infer.py"
    # Prefer a first-party wrapper when it exists.
    if tool.get("runnable") and venv and wrapper.exists():
        py = f"{venv_bin}/bin/python"
        cmd = f'"{py}" "{wrapper}" --song "$SONG" --out "$OUT" --model-root "$MODEL_ROOT" --code-root "$CODE_ROOT"'
        if paths.get("ref"):
            cmd += ' --ref "$REF"'
        return expand(cmd, mapping)
    if tool.get("group") == "listen" and tool.get("runnable") and venv and generic.exists():
        py = f"{venv_bin}/bin/python"
        extra = ""
        if tid == "mimo-audio":
            extra = ' --tokenizer "$MODEL_ROOT/hf/XiaomiMiMo/MiMo-Audio-Tokenizer"'
        if tid == "voxtral":
            extra += " --prefer-vllm"
        model = tool.get("hf_id")
        cmd = (
            f'"{py}" "{generic}" --tool {tid} --song "$SONG" --out "$OUT" '
            f'--model "$MODEL_ROOT/hf/{model}"{extra}'
        )
        return expand(cmd, mapping)
    return expand(tool.get("run_command") or "echo missing command && exit 2", mapping)


SKIP_STATUS = {
    "no_official_weights", "hosted_api_only", "no_public_code",
    "not_a_pod_job", "not_headless_pod",
}


def run_one(tool, song: Path, args, env_base) -> dict:
    tid = tool["id"]
    sname = song_stem(song)
    out_dir = Path(args.out) / sname / tid
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "stdout.log"
    started = time.time()
    row = {
        "tool": tid,
        "song": sname,
        "seconds": "",
        "peak_memory": "",
        "status": "",
        "output_paths": "",
        "log_path": str(log_path),
        "notes": "",
    }

    if not tool.get("runnable") or tool.get("status") in SKIP_STATUS:
        row["status"] = "skipped"
        row["notes"] = tool.get("status") or "not runnable"
        row["seconds"] = "0"
        log_path.write_text(f"SKIP {tid}: {row['notes']}\n")
        (out_dir / "settings.json").write_text(json.dumps({"skipped": True, "reason": row["notes"]}, indent=2))
        return row

    if args.only_groups and tool.get("group") not in args.only_groups:
        row["status"] = "skipped"
        row["notes"] = "filtered by --only-groups"
        row["seconds"] = "0"
        return row

    # Check for missing required checkpoint for awkward tools
    if tid == "diff-mst":
        ckpt = Path(args.model_root) / "diff-mst"
        if not any(ckpt.glob("*")):
            row["status"] = "skipped"
            row["notes"] = "no checkpoint found at $MODEL_ROOT/diff-mst"
            row["seconds"] = "0"
            log_path.write_text(row["notes"] + "\n")
            return row
    if tid == "st-ito" and not args.reference:
        # still run in partial/embedding mode via wrapper if present
        pass

    paths = {
        "song": str(song.resolve()),
        "out": str(out_dir),
        "model_root": args.model_root,
        "code_root": args.code_root,
        "ref": str(Path(args.reference).resolve()) if args.reference else "",
        "song_dir": str(out_dir / "input_copy"),
        "song_out": str(Path(args.out) / sname),
    }
    # Some official CLIs want a directory of wavs, not a single file.
    inp = Path(paths["song_dir"])
    inp.mkdir(parents=True, exist_ok=True)
    target = inp / song.name
    if not target.exists():
        try:
            os.symlink(song.resolve(), target)
        except OSError:
            shutil.copy2(song, target)

    cmd = tool_command(tool, paths, Path(args.venv_root))
    env = env_base.copy()
    env["MODEL_ROOT"] = args.model_root
    env["CODE_ROOT"] = args.code_root
    env["TORCH_HOME"] = str(Path(args.model_root) / "torch")
    env["HF_HUB_OFFLINE"] = env.get("HF_HUB_OFFLINE", "0")
    env["PYTHONUNBUFFERED"] = "1"

    if args.dry_run:
        row["status"] = "dry_run"
        row["seconds"] = "0"
        row["notes"] = cmd
        log_path.write_text(f"DRY RUN\n{cmd}\n")
        return row

    stop = threading.Event()
    holder = {}
    th = threading.Thread(target=nvidia_peak_sampler, args=(stop, holder), daemon=True)
    th.start()
    rc = run_cmd(cmd, env, cwd=str(HERE), log_path=log_path, timeout=args.timeout)
    stop.set()
    th.join(timeout=2)
    elapsed = time.time() - started
    peak_mb = holder.get("peak_mb") or 0.0
    row["seconds"] = f"{elapsed:.1f}"
    row["peak_memory"] = f"{peak_mb/1024:.2f}" if peak_mb else ""
    row["status"] = "ok" if rc == 0 else ("timeout" if rc == 124 else f"fail:{rc}")
    row["output_paths"] = list_outputs(out_dir)
    # Always write a status sidecar
    (out_dir / "run_meta.json").write_text(json.dumps({
        "tool": tid, "song": sname, "rc": rc, "seconds": elapsed,
        "peak_memory_gb": (peak_mb / 1024) if peak_mb else None,
        "command": cmd, "finished_at": datetime.now().astimezone().isoformat(),
    }, indent=2))
    return row


def write_csv(path: Path, rows: list[dict]):
    fields = ["tool", "song", "seconds", "peak_memory", "status", "output_paths", "log_path", "notes"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def parse_args():
    p = argparse.ArgumentParser(description="Run the audio bake-off")
    p.add_argument("--songs", nargs="+", required=True, help="Audio files to run")
    p.add_argument("--model-root", default=data_root.path("models", "MODEL_ROOT"))
    p.add_argument("--code-root", default=data_root.path("code", "CODE_ROOT"))
    p.add_argument("--venv-root", default=data_root.path("venvs", "VENV_ROOT"))
    p.add_argument("--out", default=data_root.path("out", "OUT_ROOT"))
    p.add_argument("--reference", default=None, help="Optional reference mix for ST-ITO / Diff-MST")
    p.add_argument("--light-workers", type=int, default=3)
    p.add_argument("--timeout", type=int, default=int(os.environ.get("TOOL_TIMEOUT", "1200")),
                   help="Per-tool timeout in seconds (default 20 minutes)")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--only", nargs="*", help="Only these tool ids")
    p.add_argument("--skip", nargs="*", default=[], help="Skip these tool ids")
    p.add_argument("--include-dropped", action="store_true", help="Also run tools marked bakeoff_include=false")
    p.add_argument("--only-groups", nargs="*", help="Only these groups: split measure listen mix deliver")
    p.add_argument("--no-sync", action="store_true")
    p.add_argument("--sync-dest", default=os.environ.get("SYNC_DEST"),
                   help="rsync destination, e.g. user@box:/workspace/audio-bakeoff/results")
    p.add_argument("--gdrive", action="store_true", help="Also run the Google Drive upload step after sync")
    return p.parse_args()


def main():
    args = parse_args()
    songs = [Path(s) for s in args.songs]
    for s in songs:
        if not args.dry_run and not s.exists():
            sys.exit(f"Song not found: {s}")
        if args.dry_run and not s.exists():
            print(f"WARN: {s} does not exist (dry-run, continuing)", flush=True)

    tools = []
    only = set(args.only or [])
    skip = set(args.skip or [])
    for t in MANIFEST["tools"]:
        if only and t["id"] not in only:
            continue
        if t["id"] in skip:
            continue
        if t.get("bakeoff_include") is False and not args.include_dropped:
            continue
        tools.append(t)

    post_ids = {"checklist", "bounce"}
    light = [t for t in tools if t.get("tier") != "heavy" and t["id"] not in post_ids]
    heavy = [t for t in tools if t.get("tier") == "heavy"]
    post = [t for t in tools if t["id"] in post_ids]

    env_base = os.environ.copy()
    rows = []
    print(f"{len(songs)} song(s), {len(light)} light tools in parallel, {len(heavy)} heavy tools one at a time", flush=True)

    for song in songs:
        sname = song_stem(song) if song.exists() or args.dry_run else song_stem(song)
        print(f"\n======== {sname} ========", flush=True)

        # Light tools in parallel
        with ThreadPoolExecutor(max_workers=max(1, args.light_workers)) as ex:
            futs = {ex.submit(run_one, t, song, args, env_base): t["id"] for t in light}
            for f in as_completed(futs):
                row = f.result()
                rows.append(row)
                print(f"  light {row['tool']}: {row['status']} {row['seconds']}s mem={row['peak_memory']}", flush=True)

        # Heavy tools one at a time
        for t in heavy:
            row = run_one(t, song, args, env_base)
            rows.append(row)
            print(f"  heavy {row['tool']}: {row['status']} {row['seconds']}s mem={row['peak_memory']}", flush=True)

        # Checklist and bounce run last, after every other tool has written files.
        for t in post:
            row = run_one(t, song, args, env_base)
            rows.append(row)
            print(f"  post  {row['tool']}: {row['status']}", flush=True)

    csv_path = Path(args.out) / "results.csv"
    if args.dry_run:
        csv_path = HERE / "research" / "results_dry_run.csv"
    write_csv(csv_path, rows)
    print(f"\nWrote {csv_path}", flush=True)

    if not args.no_sync and not args.dry_run:
        sync = HERE / "scripts" / "sync_off_pod.sh"
        if sync.exists():
            cmd = ["bash", str(sync), "--out", args.out]
            if args.sync_dest:
                cmd.extend(["--dest", args.sync_dest])
            if args.gdrive:
                cmd.append("--gdrive")
            print("+", " ".join(cmd), flush=True)
            subprocess.run(cmd, check=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
