#!/usr/bin/env python3
import argparse, json, subprocess, sys
from pathlib import Path

def make_query_clip(song: str, dest: Path, seconds=10):
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Take a mid-song slice with ffmpeg if available; else copy.
    try:
        import soundfile as sf
        audio, sr = sf.read(song, always_2d=True)
        n = int(seconds * sr)
        start = max(0, (len(audio) // 2) - (n // 2))
        sf.write(str(dest), audio[start:start+n], sr)
        return dest
    except Exception:
        subprocess.run(["ffmpeg", "-y", "-ss", "00:00:30", "-t", str(seconds), "-i", song, str(dest)], check=False)
        return dest

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model-root", default="")
    ap.add_argument("--code-root", default="")
    ap.add_argument("--query", default="")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    ckpt = Path(args.model_root) / "banquet" / "ev-pre-aug.ckpt"
    query = Path(args.query) if args.query else out / "query_10s.wav"
    if not args.query:
        make_query_clip(args.song, query)
    (out / "settings.json").write_text(json.dumps({
        "ckpt": str(ckpt),
        "query": str(query),
        "note": "Official README: if unsure, use ev-pre-aug.ckpt. A 10-second mid-song clip was used as the query.",
    }, indent=2))
    code = Path(args.code_root) / "query-bandit"
    # Official command shape from README: --ckpt_path
    cands = list(code.rglob("*.py")) if code.exists() else []
    infer = next((p for p in cands if "infer" in p.name.lower() or p.name in {"separate.py","run.py"}), None)
    if infer is None:
        print("query-bandit inference script not found", file=sys.stderr)
        sys.exit(2)
    r = subprocess.run([sys.executable, str(infer), "--ckpt_path", str(ckpt),
                        "--input", args.song, "--query", str(query), "--output", str(out)])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
