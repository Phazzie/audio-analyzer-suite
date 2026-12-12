#!/usr/bin/env python3
"""Mix pod last step (lite venv). For every mix the mixers made, plus the original song:
 - a loudness-matched copy of each, all at ONE shared level, by plain gain only (no limiter, nothing else changed).
   The shared level is -14 LUFS if every copy can get there with its true peak at or under -1 dBTP; otherwise it is
   the loudest level that the peakiest copy can reach without going over -1 dBTP. Every copy then plays equally
   loud, so a louder copy can't win just by being louder;
 - one table (compare.json / compare.csv) with before/after numbers, so you compare mixes at equal loudness;
 - every Soundtrap-shaped settings file on this pod, collected into soundtrap_all.json.
Plain words: LUFS = loudness as ears hear it; dBTP = true peak (the highest point between samples), above 0 can
distort after conversion to MP3/AAC."""
import csv, json, sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C
from run_loudness import measure, true_peak
import pyloudnorm as pyln

TARGET, TP_MAX = -14.0, -1.0
MIXERS = ("megami", "text2fx", "llm2fx", "fxnorm")


def main():
    ap = C.base_parser("mix finish"); a = ap.parse_args()
    out = Path(a.out); (out / "matched").mkdir(parents=True, exist_ok=True)
    song_dir = Path(a.pod_out) / a.song_id
    mixes = [("original", Path(a.song))]
    for t in MIXERS:
        for p in sorted((song_dir / t).glob("mix_*.wav")): mixes.append((f"{t}:{p.stem}", p))
    rows, good = [], []
    for name, p in mixes:
        x, sr = C.load(p)
        L = pyln.Meter(sr).integrated_loudness(x)
        if not np.isfinite(L): rows.append({"mix": name, "file": str(p), "error": "silent"}); continue
        tp = true_peak(x, sr)
        good.append((name, p, x, sr, float(L), tp, min(TARGET, L + (TP_MAX - tp))))   # last = loudest this copy can go
    level = min([g[6] for g in good], default=TARGET)
    for name, p, x, sr, L, tp, ceiling in good:
        g = level - L
        dst = out / "matched" / (name.replace(":", "__") + ".wav")
        C.write_wav(dst, x * (10 ** (g / 20)), sr)
        m = measure(dst)
        rows.append({"mix": name, "file": str(p), "matched_file": str(dst.relative_to(out)), "lufs_before": round(L, 2),
                     "true_peak_before": round(tp, 2), "gain_db": round(g, 2), "lufs_after": m["integrated_lufs"],
                     "true_peak_after": m["true_peak_dbtp"], "lra_lu": m["loudness_range_lu"],
                     "loudest_without_clipping_lufs": round(ceiling, 2)})
    afters = [r["lufs_after"] for r in rows if r.get("lufs_after") is not None]
    spread = round(max(afters) - min(afters), 2) if afters else None
    C.write_json(out / "compare.json", {"shared_level_lufs": round(level, 2), "wanted_lufs": TARGET, "max_true_peak_dbtp": TP_MAX,
                                        "spread_after_lu": spread, "mixes": rows, "about": __doc__})
    with open(out / "compare.csv", "w", newline="") as f:
        keys = sorted({k for r in rows for k in r}); w = csv.DictWriter(f, keys); w.writeheader(); w.writerows(rows)
    allst = {}
    for p in sorted(song_dir.glob("*/soundtrap_settings.json")):
        allst[p.parent.name] = C.read_json(p)
    C.write_json(out / "soundtrap_all.json", allst)
    made = sum(1 for r in rows if "matched_file" in r)
    C.say(f"{made} loudness-matched copies ({len(mixes) - 1} mixes + original); settings from {len(allst)} tools")
    C.say(f"shared level {level:.2f} LUFS; copies land within {spread} LU of each other")
    if made < 2: raise SystemExit("no mixer produced a mix to compare")
    if spread is not None and spread > 0.5: raise SystemExit(f"matched copies differ by {spread} LU (should be within 0.5)")


if __name__ == "__main__":
    main()
