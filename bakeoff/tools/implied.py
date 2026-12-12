"""'Implied settings': when a mixer gives no knob values (MEGAMI, FxNorm), measure what it did to each part by
comparing the processed part with the dry part, and express that as a Soundtrap volume change plus 5 Visual EQ
bands. Labelled as measured, not read from the model. numpy only."""
import numpy as np

CENTERS = (80.0, 250.0, 1000.0, 4000.0, 10000.0)


def _band_db(x, sr, f0):
    m = x.mean(axis=1) if x.ndim == 2 else x
    n = 1 << 15
    hop = n // 2
    if len(m) < n: m = np.pad(m, (0, n - len(m)))
    win = np.hanning(n); acc = None; k = 0
    for s in range(0, len(m) - n + 1, hop * 4):  # every other hop is plenty
        S = np.abs(np.fft.rfft(m[s:s + n] * win)) ** 2
        acc = S if acc is None else acc + S; k += 1
    f = np.fft.rfftfreq(n, 1 / sr)
    lo, hi = f0 / 2 ** 0.5, f0 * 2 ** 0.5
    sel = (f >= lo) & (f < hi)
    return 10 * np.log10(acc[sel].sum() / k + 1e-20)


def _rms_db(x):
    return 10 * np.log10(np.mean(np.asarray(x, dtype=np.float64) ** 2) + 1e-20)


def implied_track(dry, wet, sr, track):
    vol = _rms_db(wet) - _rms_db(dry)
    bands = []
    for i, f0 in enumerate(CENTERS, 1):
        if f0 * 2 ** 0.5 >= sr / 2: continue
        g = (_band_db(wet, sr, f0) - _band_db(dry, sr, f0)) - vol
        bands.append({"band": i, "frequency_hz": f0, "gain_db": round(float(np.clip(g, -20, 20)), 2), "q": 1.0, "shape": "peak",
                      "from": "measured one-octave level change"})
    return {"track": track, "volume_change_db": round(float(vol), 2), "pan": None, "visual_eq": bands,
            "dynamics_compressor": None, "volume_after_compressor_db": None, "reverb": None,
            "notes": ["implied: measured by comparing this tool's processed part with the dry part, not read from the model"]}
