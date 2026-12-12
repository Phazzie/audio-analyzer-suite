#!/usr/bin/env python3
"""prep_songs.py - ON THE BOX. Makes the upload set from Taurean's 3-4 song files (WAV/FLAC/AIFF/MP3, any rate).
  s01..s04.flac  lossless, source rate and channels, 16-bit if the source is 16-bit, else 24-bit
  s00.flac       the loudest 30 seconds of song 1: every pod runs it through every tool first (smoke test)
  songs.json     ids, titles, sha256 of each FLAC and of its decoded samples, rate, length
Usage: python3 scripts/prep_songs.py --out staging/ song1.wav song2.wav song3.wav [song4.wav]
Needs numpy + soundfile (the box's lite test venv has both)."""
import argparse, hashlib, json, sys
from pathlib import Path
import numpy as np, soundfile as sf


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(4 << 20), b""): h.update(b)
    return h.hexdigest()


def write_flac(x, sr, path, sub):
    clipped = int(np.sum(np.abs(x) > 1.0)); sf.write(str(path), np.clip(x, -1, 1), sr, format="FLAC", subtype=sub)
    y, _ = sf.read(str(path), dtype="int32", always_2d=True)
    return {"file": path.name, "sha256": sha(path), "pcm_sha256": hashlib.sha256(y.tobytes()).hexdigest(), "sr": sr,
            "frames": len(y), "channels": y.shape[1], "subtype": sub, "seconds": round(len(y) / sr, 3),
            "bytes": path.stat().st_size, "clipped_in_conversion": clipped}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("songs", nargs="+")
    ap.add_argument("--clip-s", type=float, default=30.0)
    a = ap.parse_args()
    if not 1 <= len(a.songs) <= 4: sys.exit("give 1 to 4 songs")
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True); entries = []
    first = None
    for i, p in enumerate(a.songs, 1):
        info = sf.info(p); x, sr = sf.read(p, dtype="float32", always_2d=True)
        sub = "PCM_16" if info.subtype == "PCM_16" else "PCM_24"
        e = {"id": f"s{i:02d}", "title": Path(p).stem, "source_file": str(p), "source_subtype": info.subtype, **write_flac(x, sr, out / f"s{i:02d}.flac", sub)}
        if e["frames"] / sr < 12: sys.exit(f"{p}: under 12 s (MEGAMI needs 11.9 s)")
        if sub == "PCM_24" and info.subtype not in ("PCM_24", "PCM_32", "FLOAT", "DOUBLE"): e["note"] = f"source {info.subtype} stored as 24-bit"
        entries.append(e)
        if first is None: first = (x, sr, sub)
    x, sr, sub = first; n = int(a.clip_s * sr)
    if len(x) > n:
        e2 = np.concatenate([[0], np.cumsum((x.astype(np.float64) ** 2).mean(axis=1))])
        starts = np.arange(0, len(x) - n, sr); s0 = int(starts[int(np.argmax(e2[starts + n] - e2[starts]))])
    else: s0 = 0
    clip = x[s0:s0 + n]
    entries.insert(0, {"id": "s00", "title": f"smoke clip: {entries[0]['title']} {s0 / sr:.1f}-{(s0 + len(clip)) / sr:.1f}s", "clip_of": "s01",
                       "clip_start_s": round(s0 / sr, 3), **write_flac(clip, sr, out / "s00.flac", sub)})
    (out / "songs.json").write_text(json.dumps(entries, indent=2))
    for e in entries: print(f"{e['id']}  {e['seconds']:7.1f}s  {e['sr']} Hz  {e['channels']} ch  {e['subtype']}  {e['bytes'] / 1e6:6.1f} MB  {e['title']}")
    big = [e["id"] for e in entries if e["bytes"] > 95e6]
    if big: print("note: over 95 MB, uploads in 8 MB chunks anyway:", big)


if __name__ == "__main__":
    main()
