#!/usr/bin/env python3
"""Text2FX (text2fx venv). Prompts come from the mix pod's listener (music-flamingo for_mixers.json text2fx_prompts).
Text2FX searches EQ + compressor settings on a mono 44.1 kHz copy, so we let it search on the loudest 30 s of the song,
then re-apply the found settings with dasp_pytorch to the FULL stereo song at the source rate (the compressor
side-chain is scaled so it hears the same level Text2FX heard on mono)."""
import glob, json, os, sys, time
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C, soundtrap as ST


def loudest_excerpt(x, sr, secs=30.0):
    n = int(secs * sr)
    if len(x) <= n: return x
    m = (x.mean(axis=1) ** 2); hop = sr
    c = np.concatenate([[0], np.cumsum(m)])
    starts = np.arange(0, len(x) - n, hop)
    e = c[starts + n] - c[starts]
    s = int(starts[int(np.argmax(e))]); return x[s:s + n]


def apply_full(x, sr, params, device):
    import torch
    from dasp_pytorch import functional as F
    t = torch.tensor(x.T[None], dtype=torch.float32, device=device)  # (1, ch, n)
    P = lambda d: {k: torch.tensor([[float(v)]], device=device) for k, v in d.items()}
    if "ParametricEQ" in params:
        eq = dict(params["ParametricEQ"])
        nyq_lim = sr / 2 - 1000
        for k in ("band3_cutoff_freq", "high_shelf_cutoff_freq"):
            if k in eq: eq[k] = min(float(eq[k]), nyq_lim)
        t = F.parametric_eq(t, sr, **P(eq))
    if "Compressor" in params:
        ch = t.shape[1]
        t = F.compressor(t / ch, sr, **P(params["Compressor"])) * ch  # side-chain = channel SUM in dasp -> scale so it equals the mono level
    return t[0].detach().cpu().numpy().T


def main():
    ap = C.base_parser("text2fx"); ap.add_argument("--listener", default="music-flamingo"); ap.add_argument("--iters", type=int, default=300)
    a = ap.parse_args()
    import torch
    torch.manual_seed(0)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    fm = C.read_json(Path(a.pod_out) / a.song_id / a.listener / "for_mixers.json")
    prompts = (fm or {}).get("text2fx_prompts") or []
    if not prompts: raise SystemExit(f"no text2fx prompts from {a.listener} for {a.song_id} (listener failed or gave none)")
    x, sr = C.load(a.song)
    ex = loudest_excerpt(x, sr); work = out / "_work"; work.mkdir(exist_ok=True)
    C.write_wav(work / "excerpt.wav", ex, sr)
    from text2fx.apply import main as t2f
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    iters = 10 if a.smoke else a.iters
    tracks, raw = [], {}
    for i, p in enumerate(prompts[:2], 1):
        t0 = time.time()
        t2f(str(work / "excerpt.wav"), ["eq", "compressor"], p, export_dir=str(work / f"p{i}"), learning_rate=0.01,
            params_init_type="random", n_iters=iters, criterion="cosine-sim", model="ms_clap")
        fx = sorted(glob.glob(str(work / f"p{i}" / "**" / "FXparams.json"), recursive=True))
        if not fx: raise SystemExit(f"text2fx wrote no FXparams.json for prompt {p!r}")
        params = json.load(open(fx[-1]))
        y = apply_full(x, sr, params, dev)
        C.write_wav(out / f"mix_text2fx_{i}.wav", y, sr)
        eq, notes = ST.from_dasp_eq(params.get("ParametricEQ", {}))
        comp, makeup = ST.from_dasp_compressor(params.get("Compressor", {}))
        tr = ST.empty_track("full_mix"); tr.update(visual_eq=eq, dynamics_compressor=comp, volume_after_compressor_db=makeup,
                                                   notes=notes + [f"prompt {i}: {p}", f"output file: mix_text2fx_{i}.wav"])
        tracks.append(tr); raw[f"prompt_{i}"] = {"prompt": p, "params": params, "iters": iters, "seconds": round(time.time() - t0, 1)}
    C.write_json(out / "settings_raw.json", raw)
    ST.write(out / "soundtrap_settings.json", ST.doc(a.song_id, "text2fx", tracks, {"prompt_source": a.listener}))




if __name__ == "__main__":
    main()
