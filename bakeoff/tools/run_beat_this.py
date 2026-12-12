#!/usr/bin/env python3
"""Beat This! (beat venv): every beat and every downbeat (the "1" of each bar), in seconds.
Writes beats.json and beats.tsv (time <tab> beat number in the bar, 1 = downbeat), the upstream CLI's format.
Minimal post-processing (dbn=False; the DBN option needs madmom, not installed)."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import base_parser, say, write_json


def main():
    a = base_parser("beat this").parse_args()
    import torch
    from beat_this.inference import File2Beats
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    ckpt = Path(a.model_root) / "beat_this" / "final0.ckpt"
    beats, downbeats = File2Beats(checkpoint_path=str(ckpt) if ckpt.exists() else "final0", device=dev, dbn=False)(a.song)
    beats = [float(x) for x in np.asarray(beats).ravel()]; downbeats = [float(x) for x in np.asarray(downbeats).ravel()]
    dset = set(round(d, 4) for d in downbeats)
    rows = []; n = 0
    for b in beats:
        n = 1 if round(b, 4) in dset else (n + 1 if n else 0)
        rows.append((b, n))
    out = Path(a.out)
    bpm = round(60.0 / float(np.median(np.diff(beats))), 2) if len(beats) > 2 else None
    write_json(out / "beats.json", {"beats_seconds": beats, "downbeats_seconds": downbeats, "tempo_bpm_from_beats": bpm,
                                    "device": dev, "checkpoint": str(ckpt) if ckpt.exists() else "final0"})
    (out / "beats.tsv").write_text("".join(f"{t:.4f}\t{k}\n" for t, k in rows))
    say(f"{len(beats)} beats, {len(downbeats)} downbeats, ~{bpm} BPM")


if __name__ == "__main__":
    main()
