#!/usr/bin/env python3
import argparse, json
from pathlib import Path
import numpy as np
import soundfile as sf
import pyloudnorm as pyln

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model-root", default="")
    ap.add_argument("--code-root", default="")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    audio, sr = sf.read(args.song, always_2d=True)
    meter = pyln.Meter(sr)
    # pyloudnorm expects (n, ch) or mono
    loudness = float(meter.integrated_loudness(audio))
    peak = float(np.max(np.abs(audio)))
    report = {
        "integrated_loudness_lufs": round(loudness, 2),
        "sample_rate": int(sr),
        "channels": int(audio.shape[1]),
        "peak": round(peak, 6),
        "note": "Integrated loudness in LUFS. Closer to -14 is a common streaming target; this is a measurement, not advice.",
    }
    (out / "loudness.json").write_text(json.dumps(report, indent=2))
    (out / "report.txt").write_text(f"Integrated loudness: {loudness:.2f} LUFS\nPeak: {peak:.4f}\n")
    print("wrote", out / "loudness.json")

if __name__ == "__main__":
    main()
