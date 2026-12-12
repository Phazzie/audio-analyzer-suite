#!/usr/bin/env python3
"""LLM2Fx text mode (nvidia venv), Mistral-7B-Instruct-v0.3, following llm2fx/inference/text2fx/run_llm.py:
system prompt + instruction_eq.txt + dsp_eq.py source + librosa features of OUR stem + 5 in-context examples, then
'QUESTION: please design a eq audio effects for a {word} {inst} sound. ANSWER:'. Sampling settings as the repo.
The word per part comes from the mix pod listener's llm2fx_descriptors; the features are measured on our Demucs stem.
EQ is applied per stem at the source rate with dasp_pytorch and the stems are summed into mix_llm2fx.wav."""
import json, os, random, sys, time
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C, soundtrap as ST, listen_common as LC

SYSTEM_PROMPT = """
You are an expert audio engineer and music producer specializing in sound design and audio processing.
Your task is to translate descriptive timbre words into specific audio effects parameters that will achieve the desired sound character.
You have deep knowledge of equalizers and understand how they shape timbre. You MUST respond with ONLY a valid JSON object.
"""
INST = {"vocals": "vocal", "bass": "bass", "drums": "drums", "other": "guitar and keys"}
TRACK = {"vocals": "lead_vocal", "bass": "bass", "drums": "drums", "other": "other"}
KEYS = [f"{b}_{p}" for b in ("low_shelf", "band0", "band1", "band2", "band3", "high_shelf") for p in ("gain_db", "cutoff_freq", "q_factor")]


def ranges(sr):
    top = sr / 2 - 1000
    r = {"low_shelf_cutoff_freq": (20, 2000), "band0_cutoff_freq": (80, 2000), "band1_cutoff_freq": (2000, 8000),
         "band2_cutoff_freq": (8000, 12000), "band3_cutoff_freq": (12000, top), "high_shelf_cutoff_freq": (4000, top)}
    for b in ("low_shelf", "band0", "band1", "band2", "band3", "high_shelf"):
        r[f"{b}_gain_db"] = (-20, 20); r[f"{b}_q_factor"] = (0.1, 6.0)
    return r


def build_input(base, word, inst, feats, rng):
    p = base / "llm2fx-1" / "llm2fx" / "inference" / "text2fx"
    instruction = (p / "prompt" / "instruction_eq.txt").read_text()
    code = (p / "incontext" / "functions" / "dsp_eq.py").read_text()
    db = []
    for f in sorted(os.listdir(p / "incontext" / "examples")):
        fx, i, w = f[:-5].split("_")
        if fx != "eq" or w == word: continue
        db.append(f"QUESTION: please design a eq audio effects for a {w} {i} sound.\n ANSWER: {json.load(open(p / 'incontext' / 'examples' / f))}")
    ex = "".join(e + "\n\n" for e in rng.sample(db, 5))
    q = f"QUESTION: please design a eq audio effects for a {word} {inst} sound.\n ANSWER:"
    return f"{instruction}\n\n # Signal processing function\n\n {code}\n\n # Input audio feature\n\n {feats}\n\n # Incontext examples\n\n {ex}\n\n {q}"


def main():
    ap = C.base_parser("llm2fx"); ap.add_argument("--listener", default="music-flamingo"); ap.add_argument("--stems-tool", default="htdemucs-4")
    a = ap.parse_args()
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from dasp_pytorch import functional as F
    base = Path(a.code_root) / "LLM2Fx"
    sys.path.insert(0, str(base / "llm2fx-1" / "llm2fx" / "inference" / "text2fx"))
    from incontext.audio.dsp_feature import extract_audio_features
    out = Path(a.out); (out / "stems_processed").mkdir(parents=True, exist_ok=True)
    words = ((C.read_json(Path(a.pod_out) / a.song_id / a.listener / "for_mixers.json") or {}).get("llm2fx_descriptors") or {})
    words = {k.strip().lower(): v.strip().lower().split()[0] for k, v in words.items() if isinstance(v, str) and v.strip()}
    if not words: raise SystemExit(f"no llm2fx descriptors from {a.listener} for {a.song_id}")
    stems = C.stems_of(a.pod_out, a.song_id, a.stems_tool)
    if not stems: raise SystemExit(f"no {a.stems_tool} stems for {a.song_id}")
    mp = Path(os.environ.get("LLM2FX_MODEL_DIR") or Path(a.model_root) / "hf" / "mistralai" / "Mistral-7B-Instruct-v0.3")  # env override = box CPU test only
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(mp)
    model = AutoModelForCausalLM.from_pretrained(mp, dtype=torch.bfloat16 if dev == "cuda" else torch.float32).to(dev).eval()
    rng = random.Random(0); torch.manual_seed(0)
    mix, sr0, tracks, raw = None, None, [], {}
    for name, path in stems.items():
        x, sr = C.load(path); sr0 = sr0 or sr
        word = words.get(name) or words.get(TRACK.get(name, ""), None)
        y, entry = x, {"word": word}
        if word:
            feats = extract_audio_features(str(path))
            text_in = build_input(base, word, INST.get(name, name), feats, rng)
            msgs = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": text_in}]
            ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True).to(dev)
            obj = None
            for attempt in range(1, 3):
                with torch.no_grad():
                    o = model.generate(**ids, max_new_tokens=1024, temperature=1.0, top_p=0.9, top_k=250,
                                       repetition_penalty=1.0, do_sample=True, num_beams=1, pad_token_id=tok.eos_token_id)
                resp = tok.decode(o[0][ids["input_ids"].shape[1]:], skip_special_tokens=True)
                obj = LC.parse_json(resp.replace("```json", "").replace("```", ""))
                if isinstance(obj, dict) and isinstance(obj.get("eq"), dict) and all(k in obj["eq"] for k in KEYS): break
                obj = None
            entry.update(response=resp, attempts=attempt)
            if obj:
                eq, clamped = {}, []
                for k, (lo, hi) in ranges(sr).items():
                    v = float(obj["eq"][k]); c = min(max(v, lo), hi)
                    if c != v: clamped.append(f"{k} {v} -> {c}")
                    eq[k] = c
                t = torch.tensor(x.T[None], dtype=torch.float32, device=dev)
                y = F.parametric_eq(t, sr, **{k: torch.tensor([[v]], device=dev) for k, v in eq.items()})[0].cpu().numpy().T
                bands, notes = ST.from_dasp_eq(eq)
                tr = ST.empty_track(TRACK.get(name, "other")); tr.update(visual_eq=bands, notes=notes + [f"word: {word}"] + ([f"clamped to dasp range: {c}" for c in clamped]))
                tracks.append(tr); entry.update(eq=eq, clamped=clamped, reason=obj.get("reason"))
            else:
                entry["error"] = "no valid EQ JSON after 2 tries; part left unprocessed"
        else:
            entry["error"] = "listener gave no word for this part; left unprocessed"
        raw[name] = entry
        C.write_wav(out / "stems_processed" / f"{name}.wav", y, sr)
        mix = y if mix is None else mix + C.fit_length(y, len(mix))
    if not tracks: raise SystemExit("LLM2Fx produced no usable EQ for any part")
    C.write_wav(out / "mix_llm2fx.wav", mix, sr0)
    C.write_json(out / "settings_raw.json", {"model": str(mp), "listener": a.listener, "parts": raw})
    ST.write(out / "soundtrap_settings.json", ST.doc(a.song_id, "llm2fx", tracks))


if __name__ == "__main__":
    main()
