#!/usr/bin/env python3
"""librosa measurements (lite venv): tempo, beat count, key estimate (Krumhansl-Schmuckler on a CQT chroma, with
the runner-up keys), energy per frequency band (Hz ranges, in dB and % of total), spectral centroid/roll-off,
onset rate, and per-10-second band energy so changes over the song are visible."""
import sys
from pathlib import Path

import librosa
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import base_parser, db, say, write_json

BANDS = [("20-60 Hz", 20, 60), ("60-250 Hz", 60, 250), ("250-500 Hz", 250, 500), ("500-2000 Hz", 500, 2000),
         ("2-4 kHz", 2000, 4000), ("4-6 kHz", 4000, 6000), ("6-20 kHz", 6000, 20000)]
MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
NOTES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]


def band_energy(S, freqs):
    tot = float(S.sum()) + 1e-12; out = {}
    for name, lo, hi in BANDS:
        e = float(S[(freqs >= lo) & (freqs < hi)].sum())
        out[name] = {"db": round(db(np.sqrt(e / max(S.shape[1], 1))), 2), "percent": round(100 * e / tot, 2)}
    return out


def key_estimate(y, sr):
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr).mean(axis=1)
    scores = []
    for i in range(12):
        for mode, prof in (("major", MAJ), ("minor", MIN)):
            scores.append((float(np.corrcoef(chroma, np.roll(prof, i))[0, 1]), f"{NOTES[i]} {mode}"))
    scores.sort(reverse=True)
    return {"key": scores[0][1], "correlation": round(scores[0][0], 3),
            "runners_up": [{"key": k, "correlation": round(c, 3)} for c, k in scores[1:4]]}


def main():
    a = base_parser("librosa features").parse_args()
    y, sr = librosa.load(a.song, sr=None, mono=True)
    tempo, beats = librosa.beat.beat_track(y=y, sr=sr)
    S = np.abs(librosa.stft(y, n_fft=4096, hop_length=1024)) ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=4096)
    per10 = []
    fps = sr / 1024
    for s in range(0, S.shape[1], int(10 * fps)):
        seg = S[:, s:s + int(10 * fps)]
        if seg.shape[1] < 2: continue
        per10.append({"start_s": round(s / fps, 1), "bands": {k: v["db"] for k, v in band_energy(seg, freqs).items()}})
    onsets = librosa.onset.onset_detect(y=y, sr=sr, units="time")
    res = {"seconds": round(len(y) / sr, 3), "sample_rate": sr,
           "tempo_bpm": round(float(np.atleast_1d(tempo)[0]), 2), "beats_found": int(len(beats)),
           "key_estimate": key_estimate(y, sr), "band_energy": band_energy(S, freqs), "band_energy_every_10s": per10,
           "spectral_centroid_hz": round(float(librosa.feature.spectral_centroid(S=np.sqrt(S), sr=sr).mean()), 1),
           "spectral_rolloff_85_hz": round(float(librosa.feature.spectral_rolloff(S=np.sqrt(S), sr=sr).mean()), 1),
           "onsets_per_second": round(len(onsets) / max(len(y) / sr, 1e-6), 3)}
    write_json(Path(a.out) / "features.json", res)
    say(f"tempo {res['tempo_bpm']} key {res['key_estimate']['key']}")


if __name__ == "__main__":
    main()
