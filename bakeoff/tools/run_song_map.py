#!/usr/bin/env python3
"""Song map (lite venv): one file that lines everything up on the song's timeline, merged from what this pod made:
beats + downbeats + bar numbers (Beat This!), sections (SongFormer), lyric lines and words (WhisperX), vocal phrase
starts (from the lead-vocal stem's level), loudest/quietest spots and the short-term loudness curve (loudness meter),
key/tempo/tags (Essentia, librosa), crowded frequency bands (band energy).
Writes song_map.json, markers.csv, audacity_labels.txt (File > Import > Labels) and resolve_markers.edl
(DaVinci Resolve: Timeline > Import > Timeline Markers from EDL)."""
import csv, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import base_parser, info, load, read_json, say, stems_of, tool_dir, write_json

COLORS = {"section": "ResolveColorBlue", "downbeat": "ResolveColorCream", "lyric": "ResolveColorGreen",
          "vocal_phrase": "ResolveColorYellow", "loudness": "ResolveColorRed"}


def phrases(path, frame=0.05, gap=0.35, min_len=0.3, rel_db=-35.0):
    x, sr = load(path); m = x.mean(axis=1); h = int(frame * sr)
    n = len(m) // h
    if n == 0: return []
    r = np.sqrt(np.mean(m[: n * h].reshape(n, h) ** 2, axis=1) + 1e-12)
    lv = 20 * np.log10(r); on = lv > (lv.max() + rel_db)
    out = []; start = None; last = None
    for i, v in enumerate(on):
        t = i * frame
        if v:
            if start is None: start = t
            last = t + frame
        elif start is not None and t - last >= gap:
            if last - start >= min_len: out.append((start, last))
            start = None
    if start is not None and last - start >= min_len: out.append((start, last))
    return out


def tc(t, fps):
    f = int(round(t * fps)); return f"{f // (3600 * fps):02d}:{f // (60 * fps) % 60:02d}:{f // fps % 60:02d}:{f % fps:02d}"


def main():
    ap = base_parser("song map"); ap.add_argument("--fps", type=int, default=24)
    a = ap.parse_args()
    P = lambda tool, f: read_json(tool_dir(a.pod_out, a.song_id, tool) / f)
    src = info(a.song)
    beats = P("beat-this", "beats.json") or {}
    secs = (P("songformer", "sections.json") or {}).get("sections", [])
    lyr = P("whisperx", "lyrics.json") or {}
    loud = (P("loudness", "loudness.json") or {}).get("song", {})
    feat = P("librosa", "features.json") or {}
    ess = P("essentia", "essentia.json") or {}
    band = P("band-energy", "band_energy.json") or {}
    vocal = None
    for tool, stem in (("karaoke", "lead_vocal"), ("bs-roformer", "vocals"), ("htdemucs-4", "vocals")):
        st = stems_of(a.pod_out, a.song_id, tool)
        if stem in st: vocal = (f"{tool}:{stem}", st[stem]); break
    vph = phrases(vocal[1]) if vocal else []
    downs = beats.get("downbeats_seconds", [])
    bars = [{"bar": i + 1, "start_s": round(t, 3)} for i, t in enumerate(downs)]
    markers = []
    for s in secs: markers.append((s["start_s"], s["end_s"], "section", s["label"]))
    for b in bars: markers.append((b["start_s"], b["start_s"], "downbeat", f"bar {b['bar']}"))
    for l in lyr.get("lines", []):
        if l.get("start") is not None: markers.append((l["start"], l.get("end") or l["start"], "lyric", l["text"][:80]))
    for s, e in vph: markers.append((s, e, "vocal_phrase", "vocal phrase"))
    for k in ("loudest_3s", "quietest_3s_above_silence"):
        if k in loud: markers.append((loud[k]["centre_s"], loud[k]["centre_s"], "loudness", f"{k.replace('_', ' ')} {loud[k]['lufs']} LUFS"))
    markers.sort(key=lambda m: (m[0], m[2]))
    found = {"beats": bool(beats), "sections": bool(secs), "lyrics": bool(lyr), "loudness": bool(loud),
             "librosa": bool(feat), "essentia": bool(ess), "band_energy": bool(band), "vocal_stem": vocal[0] if vocal else None}
    sm = {"song_id": a.song_id, "file": a.song, "seconds": round(src["seconds"], 3), "sample_rate": src["sr"],
          "inputs_found": found,
          "tempo_bpm": {"beat_this": beats.get("tempo_bpm_from_beats"), "essentia": ess.get("tempo_bpm"), "librosa": feat.get("tempo_bpm")},
          "key": {"essentia_for_genre": ess.get("key_for_genre"), "librosa": (feat.get("key_estimate") or {}).get("key")},
          "tags": ess.get("tags"),
          "loudness": {k: loud.get(k) for k in ("integrated_lufs", "loudness_range_lu", "true_peak_dbtp", "short_term_lufs_every_1s")},
          "sections": secs, "bars": bars, "beats_seconds": beats.get("beats_seconds", []),
          "lyrics": {"lines": lyr.get("lines", []), "word_count": len(lyr.get("words", []))},
          "vocal_phrases": [{"start_s": round(s, 2), "end_s": round(e, 2)} for s, e in vph],
          "crowded_bands": band.get("crowded", []),
          "markers": [{"start_s": round(s, 3), "end_s": round(e, 3), "type": t, "label": l} for s, e, t, l in markers]}
    out = Path(a.out); write_json(out / "song_map.json", sm)
    with open(out / "markers.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["start_s", "end_s", "type", "label"])
        for s, e, t, l in markers: w.writerow([f"{s:.3f}", f"{e:.3f}", t, l])
    (out / "audacity_labels.txt").write_text("".join(f"{s:.6f}\t{e:.6f}\t{t}: {l}\n" for s, e, t, l in markers))
    edl = [f"TITLE: {a.song_id} markers", "FCM: NON-DROP FRAME", ""]
    for i, (s, e, t, l) in enumerate([m for m in markers if m[2] != "downbeat"], 1):
        dur = max(1, int(round((e - s) * a.fps)))
        edl += [f"{i:03d}  001      V     C        {tc(s, a.fps)} {tc(s + dur / a.fps, a.fps)} {tc(s, a.fps)} {tc(s + dur / a.fps, a.fps)}  ",
                f" |C:{COLORS.get(t, 'ResolveColorBlue')} |M:{t}: {l.replace('|', '/')} |D:{dur}", ""]
    (out / "resolve_markers.edl").write_text("\n".join(edl))
    say(f"{len(markers)} markers ({len(secs)} sections, {len(bars)} bars, {len(lyr.get('lines', []))} lyric lines, {len(vph)} vocal phrases)")


if __name__ == "__main__":
    main()
