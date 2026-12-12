#!/usr/bin/env python3
"""Measure how much energy sits in low, mid, and high ranges of a song.

This is a small custom helper (no pretrained weights). Output is a JSON report
with plain-language band names and numeric levels.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import soundfile as sf

# Frequency edges in Hz. Names are plain on purpose.
BANDS = [
    ("sub_bass", 20, 60),
    ("bass", 60, 150),
    ("low_mid", 150, 400),
    ("mid", 400, 2000),
    ("high_mid", 2000, 6000),
    ("air", 6000, 16000),
]


def analyze(path: Path) -> dict:
    audio, sr = sf.read(str(path), always_2d=True)
    # mix to mono for the measurement
    mono = audio.mean(axis=1).astype(np.float64)
    n = len(mono)
    duration = n / sr
    # Hann-windowed FFT of the whole file is heavy for long songs; use short
    # overlapping frames and average the power.
    frame = 4096
    hop = 2048
    window = np.hanning(frame)
    freqs = np.fft.rfftfreq(frame, 1.0 / sr)
    acc = np.zeros(freqs.shape[0], dtype=np.float64)
    count = 0
    for start in range(0, max(1, n - frame + 1), hop):
        chunk = mono[start:start + frame]
        if len(chunk) < frame:
            chunk = np.pad(chunk, (0, frame - len(chunk)))
        spec = np.fft.rfft(chunk * window)
        acc += (spec.real ** 2 + spec.imag ** 2)
        count += 1
    if count:
        acc /= count
    total = acc.sum() or 1.0
    bands = []
    for name, lo, hi in BANDS:
        mask = (freqs >= lo) & (freqs < hi)
        energy = float(acc[mask].sum())
        share = energy / total
        # level in dB relative to the full-band energy, floored
        db = 10.0 * np.log10(max(share, 1e-12))
        bands.append({
            "name": name,
            "low_hz": lo,
            "high_hz": hi,
            "share": round(share, 4),
            "level_db_vs_full": round(float(db), 2),
        })
    peak = float(np.max(np.abs(mono))) if n else 0.0
    rms = float(np.sqrt(np.mean(mono ** 2))) if n else 0.0
    return {
        "file": str(path),
        "duration_seconds": round(duration, 3),
        "sample_rate": int(sr),
        "channels": int(audio.shape[1]),
        "peak": round(peak, 6),
        "rms": round(rms, 6),
        "bands": bands,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = analyze(Path(args.song))
    (out / "band_mask.json").write_text(json.dumps(report, indent=2))
    (out / "report.txt").write_text(
        "Energy by range (share of the song):\n"
        + "\n".join(f"  {b['name']:10s} {b['low_hz']}-{b['high_hz']} Hz  {100*b['share']:.1f}%"
                    for b in report["bands"])
        + "\n"
    )
    print("wrote", out / "band_mask.json")


if __name__ == "__main__":
    main()
