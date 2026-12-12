#!/usr/bin/env python3
"""stub_tool.py - FAKE-POD TEST ONLY (lite venv). Stands in for a GPU tool the box cannot run, writing outputs shaped
exactly like the manifest's 'expects' so the runner, validator, downstream tools, copy-back and reports can be tested
end to end. Every folder it writes gets STUB.txt, and listen.json says "stub": true. Never used on a real pod
(only when BK_STUB_TOOLS names the tool)."""
import argparse, json, sys
from pathlib import Path
import numpy as np, soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
TEMPLATES = {   # same shapes the real wrappers write, so downstream real tools (song map, mixers' finish) can read them
    "sections.json": lambda d: {"sections": [{"start_s": 0.0, "end_s": round(d / 2, 2), "label": "stub-verse"}, {"start_s": round(d / 2, 2), "end_s": round(d, 2), "label": "stub-chorus"}]},
    "lyrics.json": lambda d: {"lines": [{"start": 1.0, "end": 3.0, "text": "stub lyric line"}], "words": [{"start": 1.0, "end": 1.5, "word": "stub"}]},
    "soundtrap_settings.json": lambda d: {"schema": "soundtrap-settings/1", "tracks": [{"track": "full_mix", "stub": True}]},
}


def song_outputs(tool, t, song, out):
    out.mkdir(parents=True, exist_ok=True); (out / "STUB.txt").write_text(f"stub output for {tool}; not a real result\n")
    x, sr = sf.read(song, dtype="float32", always_2d=True)
    for e in t["expects"]:
        if e["type"] == "stems":
            names = e["names"]; st = {}
            for n in names: sf.write(str(out / f"{n}.wav"), x / len(names), sr, subtype="PCM_24"); st[n] = f"{n}.wav"
            (out / "stems.json").write_text(json.dumps({"tool": tool, "stub": True, "stems": st, "sum_check": {"residual_vs_source_db": -120.0}}))
        elif e["type"] == "wav":
            n = 2 if e.get("min", 1) >= 2 else 1
            for i in range(n):
                p = out / e["glob"].replace("*", f"stub{i}"); p.parent.mkdir(parents=True, exist_ok=True)
                sf.write(str(p), x * 0.5, sr, subtype="PCM_24")
        elif e["type"] == "json":
            p = out / e["file"]; d = json.loads(p.read_text()) if p.exists() else {"stub": True}
            dur = len(x) / sr
            d.update(TEMPLATES.get(e["file"], lambda dur: {})(dur))
            for k in e.get("keys", []) + e.get("nonempty", []): d.setdefault(k, [{"stub": True}])
            p.write_text(json.dumps(d))
        elif e["type"] == "file":
            (out / e["name"]).write_text("stub\n" * 10)


def listen_outputs(tool, songs_file):
    import listen_common as LC
    for s in json.loads(Path(songs_file).read_text()):
        out = Path(s["out"]); out.mkdir(parents=True, exist_ok=True); (out / "STUB.txt").write_text("stub listener output\n")
        obj = {k: [] for k in LC.REQUIRED}
        obj.update({"stub": True, "heard": "stub", "text2fx_prompts": ["warm and clear vocal"],
                    "llm2fx_descriptors": {"vocals": "bright", "bass": "warm", "drums": "punchy", "other": "soft"},
                    "soundtrap_settings": {"tracks": [{"track": "lead vocal", "volume_change_db": 1.0, "visual_eq": [{"frequency_hz": 3000, "gain_db": 2, "q": 1}]}]}})
        LC.save(out, s["id"], tool, json.dumps(obj), obj, {"stub": True, "tool": tool}, "stub prompt")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tool", required=True); ap.add_argument("--manifest", required=True)
    ap.add_argument("--song"); ap.add_argument("--song-id"); ap.add_argument("--out"); ap.add_argument("--songs-file")
    a, _ = ap.parse_known_args()
    t = json.loads(Path(a.manifest).read_text())["tools"][a.tool]
    if t["kind"] == "batch": listen_outputs(a.tool, a.songs_file)
    else: song_outputs(a.tool, t, a.song, Path(a.out))
    print(f"stub {a.tool} wrote outputs", flush=True)


if __name__ == "__main__":
    main()
