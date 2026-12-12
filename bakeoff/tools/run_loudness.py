#!/usr/bin/env python3
"""Loudness meter (lite venv). For the song and for every stem the splitters on this pod made:
integrated loudness (LUFS, ITU-R BS.1770-4 via pyloudnorm), loudness range (LRA, EBU Tech 3342), true peak (dBTP,
4x oversampled), sample peak, RMS, crest factor, a short-term loudness curve (3 s window, every 1 s), the loudest
and quietest 3-second spots, stereo width (side vs mid energy) and clipped-sample count.
Plain words: LUFS = average loudness the way streaming services measure it; LRA = how much the loudness moves
between quiet and loud parts (in LU, 1 LU = 1 dB); true peak = the highest point after converting to analog,
which can be above the highest sample."""
import sys
from math import gcd
from pathlib import Path

import numpy as np
import pyloudnorm as pyln
from scipy.signal import resample_poly

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import base_parser, db, info, load, say, stems_of, tool_dir, write_json

STEM_TOOLS = ["htdemucs-4", "karaoke", "bs-roformer", "mel-roformer", "sam-audio"]


def k_weight(x, sr):
    m = pyln.Meter(sr)
    y = x.copy()
    for f in m._filters.values():           # BS.1770 K-weighting: high shelf + high pass (pyloudnorm 0.1.1)
        y = f.apply_filter(y)
    return y


def short_term(x, sr, win=3.0, hop=0.1):
    """energy-domain short-term loudness at `hop` spacing (centre times). x: (n, ch)."""
    y = k_weight(x, sr)
    p = np.sum(y ** 2, axis=1)               # channel weights 1.0 for L/R
    c = np.concatenate([[0.0], np.cumsum(p)])
    w = int(win * sr); h = int(hop * sr)
    if len(p) < w:
        ms = np.array([c[-1] / max(len(p), 1)]); t = np.array([len(p) / sr / 2])
    else:
        starts = np.arange(0, len(p) - w + 1, h)
        ms = (c[starts + w] - c[starts]) / w; t = (starts + w / 2) / sr
    return t, -0.691 + 10 * np.log10(np.maximum(ms, 1e-12))


def lra(st):
    st = st[st > -70.0]
    if len(st) < 2: return None
    rel = 10 * np.log10(np.mean(10 ** (st / 10))) - 20.0
    st = st[st > rel]
    if len(st) < 2: return None
    return float(np.percentile(st, 95) - np.percentile(st, 10))


def true_peak(x, sr):
    up = 4 if sr <= 48000 else 2
    y = resample_poly(x, up, 1, axis=0)
    return db(np.max(np.abs(y))) if y.size else -120.0


def measure(path):
    x, sr = load(path)
    meter = pyln.Meter(sr)
    dur = len(x) / sr
    integ = float(meter.integrated_loudness(x)) if dur >= 0.4 else None
    t, st = short_term(x, sr)
    t1, st1 = short_term(x, sr, hop=1.0)
    peak = float(np.max(np.abs(x))) if x.size else 0.0
    rms = float(np.sqrt(np.mean(x ** 2))) if x.size else 0.0
    r = {"file": str(path), "seconds": round(dur, 3), "sample_rate": sr, "channels": x.shape[1],
         "integrated_lufs": None if integ is None or not np.isfinite(integ) else round(integ, 2),
         "loudness_range_lu": None if lra(st) is None else round(lra(st), 2),
         "true_peak_dbtp": round(true_peak(x, sr), 2), "sample_peak_dbfs": round(db(peak), 2),
         "rms_dbfs": round(db(rms), 2), "crest_factor_db": round(db(peak) - db(rms), 2),
         "clipped_samples": int(np.sum(np.abs(x) >= 0.9999)),
         "short_term_lufs_every_1s": [[round(float(a), 2), round(float(b), 2)] for a, b in zip(t1, st1)]}
    if len(st):
        i_max = int(np.argmax(st)); valid = st > -70
        i_min = int(np.argmin(np.where(valid, st, 99))) if valid.any() else 0
        r["loudest_3s"] = {"centre_s": round(float(t[i_max]), 1), "lufs": round(float(st[i_max]), 2)}
        r["quietest_3s_above_silence"] = {"centre_s": round(float(t[i_min]), 1), "lufs": round(float(st[i_min]), 2)}
    if x.shape[1] == 2:
        mid = (x[:, 0] + x[:, 1]) / 2; side = (x[:, 0] - x[:, 1]) / 2
        r["stereo"] = {"side_vs_mid_db": round(db(np.sqrt(np.mean(side ** 2))) - db(np.sqrt(np.mean(mid ** 2))), 2),
                       "lr_correlation": round(float(np.corrcoef(x[:, 0], x[:, 1])[0, 1]), 4) if x.std() > 0 else None}
    return r


def main():
    ap = base_parser("loudness meter"); ap.add_argument("--no-stems", action="store_true")
    a = ap.parse_args()
    res = {"song": measure(a.song), "stems": {}}
    if not a.no_stems:
        for tool in STEM_TOOLS:
            for name, p in stems_of(a.pod_out, a.song_id, tool).items():
                res["stems"][f"{tool}:{name}"] = {k: v for k, v in measure(p).items() if k != "short_term_lufs_every_1s"}
    res["definitions"] = __doc__.split("Plain words:")[1].strip()
    write_json(Path(a.out) / "loudness.json", res)
    s = res["song"]
    say(f"song {s['integrated_lufs']} LUFS, LRA {s['loudness_range_lu']} LU, TP {s['true_peak_dbtp']} dBTP; {len(res['stems'])} stems measured")


if __name__ == "__main__":
    main()
