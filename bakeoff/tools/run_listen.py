#!/usr/bin/env python3
"""Listeners that run in-process with transformers: music-flamingo, af-next (nvidia venv), moss-music (moss venv),
step-mini (step2 venv). Each loader follows its model card / official inference script:
 - music-flamingo: MusicFlamingoForConditionalGeneration + AutoProcessor.apply_chat_template, input_features cast to
   the model dtype, decode only the new tokens (card).
 - af-next: AutoModel + AutoProcessor, same template, repetition_penalty=1.2 (card).
 - moss-music: src.modeling_moss_music.MossMusicModel + MossMusicProcessor(enable_time_marker=True),
   processor(text=, audios=[raw]), audio_data cast, audio_input_mask = input_ids == audio_token_id (repo infer.py).
 - step-mini: Step-Audio2 repo StepAudio2 class (chat template with <|BOT|>/<|EOT|>, audio in 25 s mel chunks).
The model is loaded once and every song (30 s smoke clip first) goes through it. No text-only fallback: if a model
cannot take the audio, the song fails and the traceback is saved."""
import json, sys, time, traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import listen_common as LC

MODELS = {"music-flamingo": "nvidia/music-flamingo-2601-hf", "af-next": "nvidia/audio-flamingo-next-hf",
          "moss-music": "OpenMOSS-Team/MOSS-Music-8B-Instruct", "step-mini": "stepfun-ai/Step-Audio-2-mini"}


class Flamingo:
    def __init__(self, path, tool):
        import torch
        from transformers import AutoProcessor
        self.torch = torch; self.tool = tool
        self.proc = AutoProcessor.from_pretrained(path)
        if tool == "music-flamingo":
            from transformers import MusicFlamingoForConditionalGeneration as M
            self.gen = dict(max_new_tokens=1800, do_sample=False)
        else:
            from transformers import AutoModel as M
            self.gen = dict(max_new_tokens=1800, repetition_penalty=1.2, do_sample=False)
        self.model = M.from_pretrained(path, dtype=torch.bfloat16, device_map="cuda" if torch.cuda.is_available() else "cpu").eval()
        self.audio_tok = getattr(self.proc, "audio_token_id", None) or getattr(self.model.config, "audio_token_id", None)

    def __call__(self, prompt, wav):
        conv = [{"role": "user", "content": [{"type": "text", "text": prompt}, {"type": "audio", "path": str(wav)}]}]
        inp = self.proc.apply_chat_template(conv, tokenize=True, add_generation_prompt=True, return_dict=True).to(self.model.device)
        if "input_features" not in inp: raise RuntimeError("processor produced no input_features: the audio was not attached")
        inp["input_features"] = inp["input_features"].to(self.model.dtype)
        n_audio = int((inp["input_ids"] == self.audio_tok).sum()) if self.audio_tok is not None else int(inp["input_features"].shape[-1])
        with self.torch.inference_mode():
            out = self.model.generate(**inp, **self.gen)
        text = self.proc.batch_decode(out[:, inp["input_ids"].shape[1]:], skip_special_tokens=True)[0]
        return text, {"prompt_tokens": int(inp["input_ids"].shape[1]), "audio_tokens": n_audio, "generation": self.gen}


class Moss:
    def __init__(self, path, code_root):
        import torch
        sys.path.insert(0, str(Path(code_root) / "MOSS-Music"))
        from src.audio_io import load_audio
        from src.modeling_moss_music import MossMusicModel
        from src.processing_moss_music import MossMusicProcessor
        self.torch, self.load_audio = torch, load_audio
        self.model = MossMusicModel.from_pretrained(path, trust_remote_code=True, torch_dtype="auto", device_map="cuda:0").eval()
        self.proc = MossMusicProcessor.from_pretrained(path, trust_remote_code=True, enable_time_marker=True)
        self.gen = dict(max_new_tokens=1800, do_sample=True, num_beams=1, temperature=1.0, top_p=0.8, top_k=50, use_cache=True)

    def __call__(self, prompt, wav):
        raw = self.load_audio(str(wav), sample_rate=self.proc.config.mel_sr)
        inp = self.proc(text=prompt, audios=[raw], return_tensors="pt").to(self.model.device)
        if inp.get("audio_data") is None: raise RuntimeError("processor produced no audio_data: the audio was not attached")
        inp["audio_data"] = inp["audio_data"].to(self.model.dtype)
        inp["audio_input_mask"] = inp["input_ids"] == self.proc.audio_token_id
        n_audio = int(inp["audio_input_mask"].sum())
        with self.torch.no_grad():
            g = self.model.generate(**inp, **self.gen)
        text = self.proc.decode(g[0, inp["input_ids"].shape[1]:], skip_special_tokens=True)
        return text, {"prompt_tokens": int(inp["input_ids"].shape[1]), "audio_tokens": n_audio, "generation": self.gen}


class StepMini:
    def __init__(self, path, code_root):
        sys.path.insert(0, str(Path(code_root) / "Step-Audio2"))
        from stepaudio2 import StepAudio2
        self.m = StepAudio2(str(path))
        self.gen = dict(max_new_tokens=1800, temperature=0.7, repetition_penalty=1.05, top_p=0.9, do_sample=True)

    def __call__(self, prompt, wav):
        msgs = [{"role": "system", "content": "You are an experienced mixing engineer who listens carefully and answers in JSON."},
                {"role": "human", "content": [{"type": "text", "text": prompt}, {"type": "audio", "audio": str(wav)}]},
                {"role": "assistant", "content": None}]
        parts, mels = self.m.apply_chat_template(msgs)
        n_audio = sum(p.count("<audio_patch>") for p in parts if isinstance(p, str))
        if not mels or n_audio == 0: raise RuntimeError("no audio mel chunks built: the audio was not attached")
        _, text, _ = self.m(msgs, **self.gen)
        return text, {"audio_tokens": n_audio, "audio_chunks_25s": len(mels), "generation": self.gen}


def main():
    ap = LC_parser()
    a = ap.parse_args()
    songs = LC.songs_list(a.songs_file)
    local = Path(a.model_root) / "hf" / MODELS[a.model_id]
    if not (local / "config.json").exists(): raise SystemExit(f"model files missing: {local}")
    t0 = time.time()
    if a.model_id in ("music-flamingo", "af-next"): runner = Flamingo(local, a.model_id)
    elif a.model_id == "moss-music": runner = Moss(local, a.code_root)
    else: runner = StepMini(local, a.code_root)
    load_s = round(time.time() - t0, 1); print(f"{a.model_id} loaded in {load_s}s", flush=True)
    ok_any = False
    for s in songs:
        out = Path(s["out"]); out.mkdir(parents=True, exist_ok=True)
        meta = {"tool": a.model_id, "model": MODELS[a.model_id], "model_path": str(local), "song_id": s["id"],
                "audio_file": s["listen_wav"], "seconds": s["seconds"], "load_seconds": load_s}
        prompt = ""
        try:
            prompt, used = LC.build_prompt(a.pod_out, s["id"], s["seconds"]); meta["measurements_used"] = used
            t = time.time(); text, m = runner(prompt, s["listen_wav"]); meta.update(m)
            obj = LC.parse_json(text); meta["attempts"] = 1
            if LC.check(obj):
                text2, m2 = runner(prompt + "\n\nReturn only the JSON object, starting with { and ending with }.", s["listen_wav"])
                obj2 = LC.parse_json(text2); meta["attempts"] = 2
                if not LC.check(obj2): text, obj = text2, obj2
                else: text = text + "\n\n===== retry =====\n" + text2
            meta["generate_seconds"] = round(time.time() - t, 1)
            ok = LC.save(out, s["id"], a.model_id, text, obj, meta, prompt); ok_any |= ok
            print(f"{s['id']}: {'ok' if ok else 'answer not valid JSON'} ({meta['generate_seconds']}s, {meta.get('audio_tokens')} audio tokens)", flush=True)
        except Exception:
            meta["error"] = traceback.format_exc()
            LC.save(out, s["id"], a.model_id, "", None, meta, prompt)
            print(f"{s['id']}: FAILED\n{meta['error']}", flush=True)
    sys.exit(0 if ok_any else 1)


def LC_parser():
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--model-id", required=True, choices=list(MODELS))
    ap.add_argument("--songs-file", required=True); ap.add_argument("--pod-out", required=True)
    ap.add_argument("--model-root", required=True); ap.add_argument("--code-root", required=True); ap.add_argument("--smoke", type=int, default=0)
    return ap


if __name__ == "__main__":
    main()
