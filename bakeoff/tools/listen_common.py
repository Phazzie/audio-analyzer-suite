"""Shared by every listener (pure Python, no numpy): build the prompt from prompts/listen_prompt.txt plus this pod's
measurements for the song, parse the model's JSON answer, save everything. There is NO text-only fallback anywhere:
if the audio cannot be fed to a model, that song fails."""
import json, os, re, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROMPT_FILE = HERE.parent / "prompts" / "listen_prompt.txt"
sys.path.insert(0, str(HERE))
import soundtrap  # noqa: E402

REQUIRED = ("heard", "parts", "problems", "soundtrap_settings")


def mmss(t):
    t = float(t); return f"{int(t // 60):02d}:{int(t % 60):02d}"


def measurements_text(pod_out, song_id):
    d = Path(pod_out) / song_id
    lo = _rj(d / "loudness" / "loudness.json") or {}
    fe = _rj(d / "librosa" / "features.json") or {}
    s = lo.get("song", {}); lines = []
    if not s and not fe:
        raise SystemExit(f"no measurements for {song_id} (loudness/librosa must run before listeners)")
    if s:
        lines.append(f"- length {mmss(s['seconds'])}; average loudness {s.get('integrated_lufs')} LUFS; loudness range {s.get('loudness_range_lu')} LU; "
                     f"true peak {s.get('true_peak_dbtp')} dBTP; clipped samples {s.get('clipped_samples')}")
        if "loudest_3s" in s:
            lines.append(f"- loudest 3 seconds around {mmss(s['loudest_3s']['centre_s'])} ({s['loudest_3s']['lufs']} LUFS); "
                         f"quietest around {mmss(s['quietest_3s_above_silence']['centre_s'])} ({s['quietest_3s_above_silence']['lufs']} LUFS)")
        st = s.get("short_term_lufs_every_1s") or []
        if st:
            lines.append("- loudness every 10 s (LUFS): " + ", ".join(f"{mmss(t)} {v}" for t, v in st[::10]))
        if s.get("stereo"):
            lines.append(f"- stereo: side vs middle {s['stereo']['side_vs_mid_db']} dB, left/right correlation {s['stereo']['lr_correlation']}")
    if fe:
        k = fe.get("key_estimate", {})
        lines.append(f"- tempo about {fe.get('tempo_bpm')} BPM; key estimate {k.get('key')} (runner-up {', '.join(r['key'] for r in k.get('runners_up', [])[:2])})")
        be = fe.get("band_energy", {})
        if be: lines.append("- share of energy by frequency range: " + ", ".join(f"{b} {v['percent']}%" for b, v in be.items()))
    return "\n".join(lines), {"loudness": bool(s), "librosa": bool(fe)}


def build_prompt(pod_out, song_id, seconds):
    tmpl = PROMPT_FILE.read_text()
    meas, used = measurements_text(pod_out, song_id)
    return tmpl.replace("{DURATION}", f"{mmss(seconds)} (mm:ss)").replace("{MEASUREMENTS}", meas), used


def parse_json(text):
    """the first complete top-level {...} in the text; tolerates code fences and trailing commas."""
    t = text.replace("```json", "```")
    if "```" in t:
        parts = t.split("```")
        t = max(parts, key=lambda p: p.count("{")) if len(parts) > 1 else t
    start = t.find("{")
    while start != -1:
        depth = 0; ins = False; esc = False
        for i in range(start, len(t)):
            c = t[i]
            if ins:
                if esc: esc = False
                elif c == "\\": esc = True
                elif c == '"': ins = False
                continue
            if c == '"': ins = True
            elif c == "{": depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    cand = t[start:i + 1]
                    for attempt in (cand, re.sub(r",\s*([}\]])", r"\1", cand)):
                        try: return json.loads(attempt)
                        except json.JSONDecodeError: pass
                    break
        start = t.find("{", start + 1)
    return None


def check(obj):
    if not isinstance(obj, dict): return ["answer is not a JSON object"]
    return [f"missing field '{k}'" for k in REQUIRED if k not in obj]


def save(out_dir, song_id, tool, raw_text, obj, meta, prompt):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "listen_raw.txt").write_text(raw_text)
    (out / "prompt_used.txt").write_text(prompt)
    problems = check(obj)
    meta = dict(meta, json_ok=not problems, json_problems=problems, saved_at=time.strftime("%Y-%m-%d %H:%M:%S %Z"))
    (out / "listen_meta.json").write_text(json.dumps(meta, indent=2, default=str))
    if obj is not None:
        (out / "listen.json").write_text(json.dumps(obj, indent=2))
        tracks = soundtrap.from_listener(obj.get("soundtrap_settings"))
        soundtrap.write(out / "soundtrap_settings.json", soundtrap.doc(song_id, tool, tracks, {"from": "listener's own suggestions"}))
        machine = {"text2fx_prompts": [p for p in (obj.get("text2fx_prompts") or []) if isinstance(p, str) and p.strip()][:2],
                   "llm2fx_descriptors": {k: v for k, v in (obj.get("llm2fx_descriptors") or {}).items() if isinstance(v, str) and v.strip()}}
        (out / "for_mixers.json").write_text(json.dumps(machine, indent=2))
    return not problems


def songs_list(songs_file):
    return json.loads(Path(songs_file).read_text())


def _rj(p):
    try: return json.loads(Path(p).read_text())
    except Exception: return None
