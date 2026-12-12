#!/usr/bin/env python3
import argparse, json
from pathlib import Path
import librosa
import numpy as np

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model-root", default="")
    ap.add_argument("--code-root", default="")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    y, sr = librosa.load(args.song, sr=None, mono=True)
    duration = librosa.get_duration(y=y, sr=sr)
    tempo, beats = librosa.beat.beat_track(y=y, sr=sr)
    tempo = float(np.atleast_1d(tempo)[0])
    rms = float(np.sqrt(np.mean(y ** 2)))
    report = {
        "duration_seconds": round(float(duration), 3),
        "sample_rate": int(sr),
        "estimated_tempo_bpm": round(tempo, 2),
        "beat_count": int(len(beats)),
        "rms": round(rms, 6),
    }
    (out / "librosa.json").write_text(json.dumps(report, indent=2))
    (out / "report.txt").write_text(
        f"Length: {duration:.2f} s\nEstimated tempo: {tempo:.1f} BPM\nBeats counted: {len(beats)}\n"
    )
    print("wrote", out / "librosa.json")

if __name__ == "__main__":
    main()
