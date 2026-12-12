#!/usr/bin/env python3
import argparse, json, subprocess, sys
from pathlib import Path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model-root", default="")
    ap.add_argument("--code-root", default="")
    ap.add_argument("--weights", default="")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    code = Path(args.code_root) / "SongFormer"
    weights = Path(args.weights) if args.weights else Path(args.model_root) / "hf" / "ASLP-lab" / "SongFormer"
    (out / "settings.json").write_text(json.dumps({"weights": str(weights), "note": "Official input rate is 24 kHz."}, indent=2))
    infer = None
    if code.exists():
        for cand in list(code.rglob("*infer*.py")) + list(code.rglob("*demo*.py")):
            infer = cand
            break
    if infer is None:
        print("SongFormer inference script not found", file=sys.stderr)
        sys.exit(2)
    r = subprocess.run([sys.executable, str(infer), "--input", args.song, "--output", str(out), "--model", str(weights)])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
