#!/usr/bin/env python3
"""Demucs v4 (htdemucs) wrapper: drums, bass, other, vocals. Demucs works at 44.1 kHz internally; float32 output,
clamp (never per-file rescale, which would break the sum), then conformed back to the source rate/length/24-bit.
Weights: $MODEL_ROOT/torch/hub/checkpoints/955717e8-8726e21a.th (pre-placed; TORCH_HOME points there)."""
import os, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import base_parser, say
from stems import finalize_stems


def main():
    ap = base_parser("demucs wrapper"); ap.add_argument("--model-name", default="htdemucs")
    a = ap.parse_args()
    out = Path(a.out); raw = out / "_raw"; raw.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TORCH_HOME=str(Path(a.model_root) / "torch"))
    import torch
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    cmd = [sys.executable, "-m", "demucs.separate", "-n", a.model_name, "--float32", "--clip-mode", "clamp",
           "-d", dev, "-o", str(raw), "--filename", "{stem}.{ext}", a.song]
    say("$", " ".join(cmd)); subprocess.run(cmd, check=True, env=env)
    d = raw / a.model_name
    got = {s: d / f"{s}.wav" for s in ("drums", "bass", "other", "vocals")}
    missing = [s for s, p in got.items() if not p.exists()]
    if missing: raise SystemExit(f"demucs wrote no {missing} in {d}: {list(d.glob('*'))}")
    finalize_stems(got, a.song, out, "htdemucs", sum_names=list(got), extra={"model": a.model_name, "device": dev})


if __name__ == "__main__":
    main()
