#!/usr/bin/env python3
import argparse, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--song", default="")
ap.add_argument("--out", required=True)
ap.add_argument("--model-root", default="")
ap.add_argument("--code-root", default="")
args = ap.parse_args()
sys.exit(subprocess.call([sys.executable, str(HERE / "bounce.py"), "--song-dir", str(Path(args.out).parent), "--out", args.out]))
