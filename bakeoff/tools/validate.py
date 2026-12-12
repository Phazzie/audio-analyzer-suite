#!/usr/bin/env python3
"""Checks one tool's outputs for one song against its 'expects' list in manifest.json (lite venv).
A tool counts as ok only when this passes. Writes <out>/_validation.json, prints one line, exit 0 ok / 1 fail / 10 skipped.
Checks:
  stems  - stems.json lists the named stems; each WAV exists, has the song's sample rate and exact length, is not
           silent/NaN; the sum-vs-source residual (from stems.json) is at or below max_residual_db when given
  wav    - files matching a glob: at least 'min'; song's sample rate; length within 1% of the song (unless
           same_length false); not silent, no NaN/inf
  json   - file parses; 'keys' present; 'nonempty' keys present and non-empty
  file   - exists with at least min_bytes
  listen - listen.json present and has every required field (tools/listen_common.check)"""
import argparse, glob, json, sys
from pathlib import Path
import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))


def wav_ok(p, ref, same_len=True):
    i = sf.info(str(p)); probs = []
    if i.samplerate != ref.samplerate: probs.append(f"{p.name}: {i.samplerate} Hz, song is {ref.samplerate}")
    if same_len and abs(i.frames - ref.frames) > max(1, ref.frames // 100): probs.append(f"{p.name}: {i.frames} frames, song {ref.frames}")
    x, _ = sf.read(str(p), dtype="float32", always_2d=True)
    if not np.isfinite(x).all(): probs.append(f"{p.name}: NaN/inf samples")
    elif float(np.max(np.abs(x))) < 1e-5: probs.append(f"{p.name}: silent")
    return probs


def check(spec, out, ref):
    t = spec["type"]
    if t == "stems":
        m = _rj(out / "stems.json")
        if not m: return ["stems.json missing or unreadable"]
        st = m.get("stems") or {}; probs = [f"stem {n} missing from stems.json" for n in spec.get("names", []) if n not in st]
        for n, f in st.items():
            p = out / f
            if not p.exists(): probs.append(f"{f} missing"); continue
            probs += wav_ok(p, ref, True)
            if sf.info(str(p)).frames != ref.frames: probs.append(f"{f}: not exactly the song's length")
        lim = spec.get("max_residual_db")
        r = (m.get("sum_check") or {}).get("residual_vs_source_db") if isinstance(m.get("sum_check"), dict) else None
        if lim is not None and r is not None and r > lim: probs.append(f"stems don't add back up: residual {r} dB > {lim} dB")
        if lim is not None and r is None: probs.append("stems.json has no sum_check residual")
        return probs
    if t == "wav":
        fs = sorted(Path(p) for p in glob.glob(str(out / spec["glob"])))
        if len(fs) < spec.get("min", 1): return [f"expected >= {spec.get('min', 1)} files matching {spec['glob']}, found {len(fs)}"]
        probs = []
        for p in fs: probs += wav_ok(p, ref, spec.get("same_length", True))
        return probs
    if t == "json":
        d = _rj(out / spec["file"])
        if d is None: return [f"{spec['file']} missing or not valid JSON"]
        probs = [f"{spec['file']}: no key {k}" for k in spec.get("keys", []) if k not in d]
        probs += [f"{spec['file']}: {k} empty" for k in spec.get("nonempty", []) if not d.get(k)]
        return probs
    if t == "file":
        p = out / spec["name"]
        return [] if p.exists() and p.stat().st_size >= spec.get("min_bytes", 1) else [f"{spec['name']} missing or too small"]
    if t == "listen":
        import listen_common as LC
        d = _rj(out / "listen.json")
        if d is None: return ["listen.json missing (the answer was not valid JSON or the model failed; see listen_meta.json)"]
        probs = LC.check(d)
        return [f"listen.json: {p}" for p in probs] if isinstance(probs, list) else ([] if not probs else ["listen.json failed checks"])
    return [f"unknown check type {t}"]


def _rj(p):
    try: return json.loads(Path(p).read_text())
    except Exception: return None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--manifest", required=True); ap.add_argument("--tool", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--song", required=True); ap.add_argument("--smoke", type=int, default=0)
    a = ap.parse_args()
    t = json.loads(Path(a.manifest).read_text())["tools"][a.tool]; out = Path(a.out)
    if (out / "skipped.json").exists():
        res = {"tool": a.tool, "status": "skipped", "why": (_rj(out / "skipped.json") or {}).get("reason")}
        code = 10
    else:
        specs = t.get("smoke_expects") if a.smoke and t.get("smoke_expects") else t["expects"]
        ref = sf.info(a.song); probs = []
        for s in specs:
            try: probs += check(s, out, ref)
            except Exception as e: probs.append(f"{s['type']} check crashed: {e!r}")
        res = {"tool": a.tool, "status": "ok" if not probs else "invalid", "problems": probs}
        code = 0 if not probs else 1
    out.mkdir(parents=True, exist_ok=True); (out / "_validation.json").write_text(json.dumps(res, indent=2))
    print(json.dumps(res)); sys.exit(code)


if __name__ == "__main__":
    main()
