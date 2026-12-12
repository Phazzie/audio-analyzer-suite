#!/usr/bin/env python3
"""prep_inputs.py - ON THE POD, lite venv. Turns the uploaded FLACs into what the tools read. Never symlinks.
inputs/songs.json (written by the box) lists {id, file, sha256, pcm_sha256, sr, frames, channels, subtype}.
For each song: check the FLAC's sha256, decode, check the decoded samples' sha256 (same bytes the box hashed), then write
  inputs/wav/<id>.wav        source rate, source channels, source bit depth (16 or 24-bit PCM)
  inputs/listen16k/<id>.wav  mono 16 kHz 16-bit copy for the listening models
and inputs/prepared.json; touches state/INPUTS_READY. Any mismatch -> state/FAILED."""
import hashlib, json, os, sys, time
from pathlib import Path
import numpy as np, soundfile as sf, soxr

BK = Path(os.environ.get("BK", "/workspace/bk")); IN = BK / "inputs"; ST = BK / "state"


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(4 << 20), b""): h.update(b)
    return h.hexdigest()


def main():
    songs = json.loads((IN / "songs.json").read_text()); out = []
    (IN / "wav").mkdir(exist_ok=True); (IN / "listen16k").mkdir(exist_ok=True)
    for s in songs:
        src = IN / s["file"]
        if sha(src) != s["sha256"]: raise SystemExit(f"{s['id']}: FLAC sha256 mismatch")
        x, sr = sf.read(str(src), dtype="int32", always_2d=True)
        if hashlib.sha256(x.tobytes()).hexdigest() != s["pcm_sha256"]: raise SystemExit(f"{s['id']}: decoded samples differ from the box's")
        if sr != s["sr"] or len(x) != s["frames"]: raise SystemExit(f"{s['id']}: sr/frames differ from songs.json")
        sub = "PCM_16" if s.get("subtype") == "PCM_16" else "PCM_24"
        wav = IN / "wav" / f"{s['id']}.wav"; sf.write(str(wav), x, sr, subtype=sub)
        m = (x.astype(np.float64).mean(axis=1) / 2 ** 31).astype(np.float32)
        l16 = soxr.resample(m, sr, 16000, quality="VHQ")
        lw = IN / "listen16k" / f"{s['id']}.wav"; sf.write(str(lw), np.clip(l16, -1, 1), 16000, subtype="PCM_16")
        out.append({**s, "wav": str(wav), "listen_wav": str(lw), "seconds": round(len(x) / sr, 3)})
        print(time.strftime("%H:%M:%S"), s["id"], f"{len(x) / sr:.1f}s {sr} Hz {x.shape[1]} ch {sub}", flush=True)
    (IN / "prepared.json").write_text(json.dumps(out, indent=2))
    (ST / "INPUTS_READY").write_text(time.strftime("%H:%M:%S"))


if __name__ == "__main__":
    try: main()
    except SystemExit as e:
        if e.code not in (0, None): (ST / "FAILED").write_text(f"input prep: {e.code}")
        raise
