#!/usr/bin/env python3
import argparse, json, subprocess, sys
from pathlib import Path

QUERIES = ["vocals", "drums", "bass", "guitar", "piano"]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model-root", default="")
    ap.add_argument("--code-root", default="")
    ap.add_argument("--ckpt", default="")
    ap.add_argument("--clap", default="")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    code = Path(args.code_root) / "AudioSep"
    ckpt = Path(args.ckpt) if args.ckpt else Path(args.model_root) / "audiosep" / "audiosep_base_4M_steps.ckpt"
    clap = Path(args.clap) if args.clap else Path(args.model_root) / "audiosep" / "music_speech_audioset_epoch_15_esc_89.98.pt"
    (out / "settings.json").write_text(json.dumps({"ckpt": str(ckpt), "clap": str(clap), "queries": QUERIES}, indent=2))
    infer = None
    if code.exists():
        for cand in [code / "pipeline.py", code / "inference.py", *code.glob("*infer*.py")]:
            if cand.exists():
                infer = cand
                break
    if infer is None:
        print("AudioSep inference script not found in clone", file=sys.stderr)
        sys.exit(2)
    rc = 0
    for q in QUERIES:
        qout = out / q.replace(" ", "_")
        qout.mkdir(exist_ok=True)
        r = subprocess.run([sys.executable, str(infer), "--audio", args.song, "--text", q,
                            "--output", str(qout), "--checkpoint", str(ckpt), "--clap", str(clap)])
        if r.returncode != 0:
            rc = r.returncode
    sys.exit(rc)

if __name__ == "__main__":
    main()
