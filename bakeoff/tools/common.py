"""Shared helpers for the tool wrappers. Needs only numpy + soundfile (soxr or scipy optional, for resampling).
Every wrapper gets the same arguments from run_bakeoff.py:
  --song <wav> --song-id sNN --out <this tool's folder> --pod-out <pod results root> --model-root --code-root --smoke 0|1
Batch tools (listeners) get --songs-file <json list of {"id","wav"}> instead of --song/--song-id/--out.
Other tools' results for the same song are at <pod-out>/<song-id>/<tool-id>/.
"""
import argparse, json, os, sys, time
from pathlib import Path

import numpy as np
import soundfile as sf


def base_parser(desc, batch=False):
    ap = argparse.ArgumentParser(description=desc)
    if batch:
        ap.add_argument("--songs-file", required=True)
    else:
        ap.add_argument("--song", required=True); ap.add_argument("--song-id", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--pod-out", required=True)
    ap.add_argument("--model-root", default=os.environ.get("MODEL_ROOT", "/workspace/bk/models"))
    ap.add_argument("--code-root", default=os.environ.get("CODE_ROOT", "/workspace/bk/code"))
    ap.add_argument("--smoke", type=int, default=0)
    return ap


def load(path, always_2d=True):
    x, sr = sf.read(str(path), dtype="float32", always_2d=always_2d)
    return x, sr


def info(path):
    i = sf.info(str(path))
    return {"sr": i.samplerate, "channels": i.channels, "frames": i.frames, "subtype": i.subtype, "seconds": i.frames / i.samplerate}


def resample(x, sr_in, sr_out):
    """x: (frames, ch) float32"""
    if sr_in == sr_out: return x
    try:
        import soxr
        return soxr.resample(x, sr_in, sr_out, quality="VHQ").astype(np.float32)
    except ImportError:
        from math import gcd
        from scipy.signal import resample_poly
        g = gcd(int(sr_in), int(sr_out))
        return resample_poly(x, sr_out // g, sr_in // g, axis=0).astype(np.float32)


def fit_length(x, frames):
    if len(x) == frames: return x
    if len(x) > frames: return x[:frames]
    pad = np.zeros((frames - len(x), x.shape[1]), dtype=x.dtype)
    return np.concatenate([x, pad], axis=0)


def match_channels(x, ch):
    if x.shape[1] == ch: return x
    if x.shape[1] == 1: return np.repeat(x, ch, axis=1)
    if ch == 1: return x.mean(axis=1, keepdims=True)
    return x[:, :ch]


def conform(x, sr, ref):
    """resample + channel-match + exact length to the reference info dict (sr, channels, frames)"""
    y = resample(x, sr, ref["sr"])
    y = match_channels(y, ref["channels"])
    return fit_length(y, ref["frames"])


def write_wav(path, x, sr, subtype="PCM_24"):
    """24-bit by default. If anything would clip (peak > 1.0) the file is written as 32-bit float instead, so no
    sample is lost; the caller records which. Returns the subtype used."""
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    peak = float(np.max(np.abs(x))) if x.size else 0.0
    if subtype == "PCM_24" and peak > 1.0:
        subtype = "FLOAT"
    sf.write(str(path), x, sr, subtype=subtype)
    return subtype


def write_json(path, obj):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, default=_json_default)); os.replace(tmp, path)


def _json_default(o):
    if isinstance(o, (np.floating,)): return float(o)
    if isinstance(o, (np.integer,)): return int(o)
    if isinstance(o, np.ndarray): return o.tolist()
    return str(o)


def tool_dir(pod_out, song_id, tool):
    return Path(pod_out) / song_id / tool


def read_json(p, default=None):
    try: return json.loads(Path(p).read_text())
    except Exception: return default


def stems_of(pod_out, song_id, tool):
    """the conformed stem WAVs another splitter wrote (names from its stems.json)."""
    d = tool_dir(pod_out, song_id, tool)
    meta = read_json(d / "stems.json") or {}
    return {n: d / f for n, f in (meta.get("stems") or {}).items() if (d / f).exists()}


def db(x):
    return float(20 * np.log10(max(float(x), 1e-12)))


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)
