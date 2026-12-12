#!/usr/bin/env python3
"""Band energy per part (lite venv): which parts carry the energy in each frequency range, and where two or more
parts pile up in the same range (for example bass and kick both strong at 60-250 Hz). Uses the stems this pod's
splitters made (Demucs: drums/bass/other/vocals; karaoke: lead/backing vocals). Over time too: every 2 seconds,
the parts holding each band."""
import sys
from pathlib import Path

import numpy as np
from scipy.signal import stft

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import base_parser, db, load, say, stems_of, write_json
from run_features import BANDS


def spec(path):
    x, sr = load(path); m = x.mean(axis=1)
    f, t, Z = stft(m, fs=sr, nperseg=4096, noverlap=3072)
    return f, t, np.abs(Z) ** 2


def main():
    ap = base_parser("band energy per part"); ap.add_argument("--crowded-share", type=float, default=25.0)
    a = ap.parse_args()
    parts = {}
    for tool, names in (("htdemucs-4", ["drums", "bass", "other"]), ("karaoke", ["lead_vocal", "backing_vocals"])):
        st = stems_of(a.pod_out, a.song_id, tool)
        for n in names:
            if n in st: parts[n] = st[n]
    if "lead_vocal" not in parts:
        st = stems_of(a.pod_out, a.song_id, "htdemucs-4")
        if "vocals" in st: parts["vocals"] = st["vocals"]
    if len(parts) < 2: raise SystemExit(f"need at least 2 stems from htdemucs-4/karaoke, found {list(parts)}")
    specs = {n: spec(p) for n, p in parts.items()}
    f, t, _ = next(iter(specs.values()))
    res = {"parts": {n: str(p) for n, p in parts.items()}, "bands": {}, "crowded": [], "timeline_every_2s": []}
    for bname, lo, hi in BANDS:
        sel = (f >= lo) & (f < hi)
        e = {n: float(S[sel].sum()) for n, (_, _, S) in specs.items()}
        tot = sum(e.values()) + 1e-12
        share = {n: round(100 * v / tot, 1) for n, v in e.items()}
        n_frames = max(next(iter(specs.values()))[2].shape[1], 1)
        res["bands"][bname] = {"share_percent": share, "level_db": {n: round(db(np.sqrt(v / n_frames)), 1) for n, v in e.items()}}
        big = [n for n, s in share.items() if s >= a.crowded_share]
        if len(big) >= 2: res["crowded"].append({"band": bname, "parts": big, "share_percent": {n: share[n] for n in big}})
    step = max(1, int(round(2.0 / (t[1] - t[0])))) if len(t) > 1 else 1
    for i in range(0, len(t), step):
        row = {"start_s": round(float(t[i]), 1)}
        for bname, lo, hi in BANDS:
            sel = (f >= lo) & (f < hi)
            e = {n: float(S[sel, i:i + step].sum()) for n, (_, _, S) in specs.items()}
            tot = sum(e.values())
            if tot <= 0: continue
            row[bname] = [n for n, v in sorted(e.items(), key=lambda kv: -kv[1]) if v / tot >= a.crowded_share / 100]
        res["timeline_every_2s"].append(row)
    res["plain_words"] = (f"A band is 'crowded' when two or more parts each hold at least {a.crowded_share:.0f}% of that "
                          "band's energy. The timeline lists, every 2 seconds, the parts holding each band.")
    write_json(Path(a.out) / "band_energy.json", res)
    say(f"{len(parts)} parts, crowded bands: {[c['band'] for c in res['crowded']]}")


if __name__ == "__main__":
    main()
