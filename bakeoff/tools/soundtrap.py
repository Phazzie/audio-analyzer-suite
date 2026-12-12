"""Convert any tool's settings into the one Soundtrap-shaped format (prompts/soundtrap_schema.json). Pure Python."""
import json, math

TRACKS = ("lead_vocal", "backing_vocals", "bass", "drums", "other", "full_mix")
PART_TO_TRACK = {"vocals": "lead_vocal", "lead vocal": "lead_vocal", "lead_vocal": "lead_vocal", "backing vocals": "backing_vocals",
                 "backing_vocals": "backing_vocals", "bass": "bass", "drums": "drums", "other": "other", "full_mix": "full_mix",
                 "mix": "full_mix", "full mix": "full_mix"}


def _num(v):
    try:
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else round(f, 2)
    except (TypeError, ValueError):
        return None


def empty_track(track):
    return {"track": track, "volume_change_db": None, "pan": None, "visual_eq": [], "dynamics_compressor": None,
            "volume_after_compressor_db": None, "reverb": None, "notes": []}


def from_dasp_eq(eq):
    """dasp 6-band parametric EQ (low shelf, band0-3 peaks, high shelf) -> Soundtrap Visual EQ (5 bands).
    The band with the smallest |gain| is dropped and named in the notes."""
    bands = []
    for key, shape in (("low_shelf", "shelf"), ("band0", "peak"), ("band1", "peak"), ("band2", "peak"), ("band3", "peak"), ("high_shelf", "shelf")):
        g, f, q = eq.get(f"{key}_gain_db"), eq.get(f"{key}_cutoff_freq"), eq.get(f"{key}_q_factor")
        if g is None or f is None: continue
        bands.append({"frequency_hz": _num(f), "gain_db": _num(g), "q": _num(q), "shape": shape, "from": key})
    notes = []
    if len(bands) > 5:
        drop = min(bands, key=lambda b: abs(b["gain_db"] or 0))
        bands.remove(drop); notes.append(f"dropped {drop['from']} ({drop['gain_db']} dB at {drop['frequency_hz']} Hz): Soundtrap Visual EQ has 5 bands")
    bands.sort(key=lambda b: b["frequency_hz"] or 0)
    for i, b in enumerate(bands, 1): b["band"] = i
    return bands, notes


def from_dasp_compressor(c):
    comp = {"threshold_db": _num(c.get("threshold_db")), "ratio": _num(c.get("ratio")), "attack_ms": _num(c.get("attack_ms")),
            "release_ms": _num(c.get("release_ms")), "knee_db": _num(c.get("knee_db"))}
    return comp, _num(c.get("makeup_gain_db"))


def from_listener(ls):
    """the listener's own soundtrap_settings block, cleaned: unknown tracks -> 'other', numbers coerced."""
    out = []
    for t in (ls or {}).get("tracks", []) if isinstance(ls, dict) else []:
        if not isinstance(t, dict): continue
        tr = empty_track(PART_TO_TRACK.get(str(t.get("track", "")).strip().lower(), "other"))
        tr["volume_change_db"] = _num(t.get("volume_change_db")); tr["pan"] = _num(t.get("pan"))
        eq = t.get("visual_eq") or []
        tr["visual_eq"] = [{"band": i + 1, "frequency_hz": _num(b.get("frequency_hz")), "gain_db": _num(b.get("gain_db")), "q": _num(b.get("q")), "shape": b.get("shape", "peak")}
                           for i, b in enumerate(eq[:5]) if isinstance(b, dict)]
        dc = t.get("dynamics_compressor")
        if isinstance(dc, dict): tr["dynamics_compressor"] = {k: _num(dc.get(k)) for k in ("threshold_db", "ratio", "attack_ms", "release_ms", "knee_db")}
        rv = t.get("reverb")
        if isinstance(rv, dict): tr["reverb"] = {"amount_percent": _num(rv.get("amount_percent"))}
        out.append(tr)
    return out


def doc(song_id, tool, tracks, extra=None):
    d = {"schema": "soundtrap-settings/1", "song_id": song_id, "source_tool": tool, "tracks": tracks,
         "check_on_screen": "Soundtrap's exact knob ranges, pan scale and reverb names are not in its public docs; confirm on screen."}
    if extra: d.update(extra)
    return d


def write(path, d):
    with open(path, "w") as f: json.dump(d, f, indent=2)
