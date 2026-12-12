#!/usr/bin/env python3
"""SAM-Audio (sam venv): pull named parts out of the song from a text description, one call per description.
Descriptions are plain part names (lowercase noun phrases, as the model card asks): lead vocals, backing vocals,
bass, drums. The song is cut into 30 s pieces with 1 s overlap (a whole song at once may not fit), crossfaded back.
SAM-Audio works in mono at 48 kHz; each part is then conformed to the song's rate/length/channels (mono copied to
both sides) as 24-bit WAV. Parts are separate pulls, so they do not have to add up to the song (no sum check).
Gated model: if SAM_ENABLED != 1 (box found HF access refused) this exits 10 = skipped, with the reason."""
import os, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import base_parser, conform, info, load, resample, say, write_json, write_wav

PROMPTS = ["lead vocals", "backing vocals", "bass", "drums"]


def main():
    ap = base_parser("sam-audio"); ap.add_argument("--model-id", default="facebook/sam-audio-large")
    ap.add_argument("--chunk-s", type=float, default=30.0); ap.add_argument("--batch", type=int, default=4)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    if os.environ.get("SAM_ENABLED", "0") != "1":
        write_json(out / "skipped.json", {"reason": "HF license for facebook/sam-audio-large not accepted on the token's account (box got 403)"})
        print("SKIP: SAM_ENABLED != 1"); sys.exit(10)
    import torch
    from sam_audio import SAMAudio, SAMAudioProcessor
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    local = Path(a.model_root) / "hf" / a.model_id
    mid = str(local) if (local / "config.json").exists() else a.model_id
    model = SAMAudio.from_pretrained(mid).to(dev).eval()
    proc = SAMAudioProcessor.from_pretrained(mid)
    msr = proc.audio_sampling_rate
    ref = info(a.song); x, sr = load(a.song)
    mono = resample(x.mean(axis=1, keepdims=True), sr, msr)[:, 0]
    C = int(a.chunk_s * msr); O = int(1.0 * msr); step = C - O
    starts = list(range(0, max(len(mono) - O, 1), step))
    stems = {}
    for prompt in (PROMPTS[:2] if a.smoke else PROMPTS):
        acc = np.zeros(len(mono), np.float32); wsum = np.zeros(len(mono), np.float32)
        for i in range(0, len(starts), a.batch):
            group = starts[i:i + a.batch]
            pieces = [torch.from_numpy(mono[s:s + C].copy()).unsqueeze(0) for s in group]
            batch = proc(audios=pieces, descriptions=[prompt] * len(pieces)).to(dev)
            with torch.inference_mode():
                r = model.separate(batch, predict_spans=False, reranking_candidates=1)
            for s, tgt in zip(group, r.target):
                y = tgt.float().cpu().numpy().ravel()[: min(C, len(mono) - s)]
                w = np.ones(len(y), np.float32)
                f = min(O, len(y) // 2)
                if s > 0 and f: w[:f] = np.linspace(0, 1, f)
                if s + len(y) < len(mono) and f: w[-f:] = np.linspace(1, 0, f)
                acc[s:s + len(y)] += y * w; wsum[s:s + len(y)] += w
        y = acc / np.maximum(wsum, 1e-6)
        name = prompt.replace(" ", "_")
        write_wav(out / f"{name}.wav", conform(y[:, None], msr, ref), ref["sr"])
        stems[name] = f"{name}.wav"; say(f"{prompt}: done")
    write_json(out / "stems.json", {"tool": "sam-audio", "model": mid, "prompts": PROMPTS, "stems": stems,
                                    "source_info": ref, "model_sample_rate": msr, "mono_model": True,
                                    "sum_check": "not applicable: each part is a separate pull and parts can overlap"})


if __name__ == "__main__":
    main()
