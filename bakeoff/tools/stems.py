"""Turn a splitter's raw output into stems that drop straight into Soundtrap and can be compared fairly:
same sample rate, channel count and exact length as the source, 24-bit WAV (32-bit float only if a sample would
clip), plus a sum check: do the stems add back up to the source?

One shared gain is fitted across the stems (audio-separator and Demucs can re-level their output); it is applied to
every stem equally and reported, so the stems keep their balance and sum back to the source level.
"""
import shutil
from pathlib import Path

import numpy as np

from common import conform, db, info, load, write_json, write_wav, say


def finalize_stems(raw, source_wav, out_dir, tool, sum_names=None, keep_raw=False, extra=None):
    """raw: {stem name: raw file path}. source_wav: what the stems should add up to (the song, or for karaoke the
    vocal stem it split). Writes <out>/<name>.wav + <out>/stems.json. Returns the stems.json dict."""
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    ref = info(source_wav)
    src, _ = load(source_wav)
    stems = {}
    for name, p in raw.items():
        x, sr = load(p)
        stems[name] = conform(x, sr, ref)
    names = sum_names or list(stems)
    missing = [n for n in names if n not in stems]
    if missing:
        raise SystemExit(f"{tool}: expected stems missing from the splitter output: {missing}; got {sorted(stems)}")
    total = sum(stems[n] for n in names)
    denom = float(np.sum(total * total))
    g = float(np.sum(total * src) / denom) if denom > 0 else 1.0
    if not np.isfinite(g) or g <= 0: g = 1.0
    if abs(db(g)) < 0.01: g = 1.0
    src_rms = float(np.sqrt(np.mean(src ** 2)) + 1e-12)
    resid = src - g * total
    resid_rms = float(np.sqrt(np.mean(resid ** 2)) + 1e-12)
    corr = float(np.corrcoef(src.ravel(), (g * total).ravel())[0, 1]) if src.size > 1 else 1.0
    files = {}; subtypes = {}
    for name, x in stems.items():
        fn = f"{name}.wav"
        subtypes[name] = write_wav(out_dir / fn, x * g, ref["sr"])
        files[name] = fn
    meta = {"tool": tool, "source": str(source_wav), "source_info": ref, "stems": files, "subtypes": subtypes,
            "sum_check": {"stems_summed": names, "shared_gain_applied_db": round(db(g), 3),
                          "residual_vs_source_db": round(db(resid_rms / src_rms), 2),
                          "correlation": round(corr, 5),
                          "plain_words": "residual_vs_source_db is how loud (stems added together) minus (source) is, "
                                         "relative to the source. -30 dB or lower means they add back almost exactly; "
                                         "-10 dB means a lot is missing or extra."},
            "raw_files": {n: str(p) for n, p in raw.items()}}
    if extra: meta.update(extra)
    write_json(out_dir / "stems.json", meta)
    say(f"{tool}: {len(files)} stems at {ref['sr']} Hz, {ref['frames']} frames each; sum residual "
        f"{meta['sum_check']['residual_vs_source_db']} dB, shared gain {meta['sum_check']['shared_gain_applied_db']} dB")
    if not keep_raw:
        for p in set(Path(p).parent for p in raw.values()):
            if p.resolve() != out_dir.resolve() and "_raw" in p.parts:
                shutil.rmtree(p, ignore_errors=True)
    return meta
