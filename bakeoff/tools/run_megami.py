#!/usr/bin/env python3
"""MEGAMI (megami venv, cwd = MEGAMI repo). Input: the mix pod's htdemucs-4 stems (copied, never linked).
MEGAMI turns stems to mono 44.1 kHz, needs every stem >= 11.9 s and equal length (they are: our stems are conformed).
We capture apply_effects() output to keep each processed part, and turn the dry-vs-processed difference into
implied Soundtrap settings. The mix is written at the source rate in 24-bit (MEGAMI's own file is 16-bit, peak-
normalised, 44.1 kHz and is kept too)."""
import glob, os, shutil, sys, time
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C, soundtrap as ST, implied as IM

TRACK = {"vocals": "lead_vocal", "bass": "bass", "drums": "drums", "other": "other"}
REL = "https://github.com/SonyResearch/MEGAMI/releases/download/v0/"


def prepare_checkpoints(repo, mroot):
    ck = repo / "checkpoints"; ck.mkdir(exist_ok=True); src = mroot / "megami"
    want = {"FxGenerator_public.pt": src / "FxGenerator_public.pt", "FxProcessor_public.pt": src / "FxProcessor_public.pt",
            "CLAP_DA_public-100000.pt": src / "CLAP_DA_public.pt", "CLAP_DA_public.pt": src / "CLAP_DA_public.pt",
            "fxenc_plusplus_default.pt": mroot / "hf" / "yytung" / "fxencoder-plusplus" / "fxenc_plusplus_default.pt"}
    for name, s in want.items():
        if not s.exists(): raise SystemExit(f"missing checkpoint {s}")
        d = ck / name
        if not d.exists() or d.stat().st_size != s.stat().st_size: shutil.copyfile(s, d)
    patched = ck / "music_audioset_epoch_15_esc_90.14.patched.pt"
    if not patched.exists():
        import torch
        orig = mroot / "hf" / "lukewys" / "laion_clap" / "music_audioset_epoch_15_esc_90.14.pt"
        if not orig.exists(): raise SystemExit(f"missing {orig}")
        ckpt = torch.load(orig, map_location="cpu", weights_only=False)
        sd = ckpt["state_dict"] if isinstance(ckpt, dict) and "state_dict" in ckpt else ckpt
        removed = [k for k in list(sd) if k.endswith("text_branch.embeddings.position_ids")]
        for k in removed: del sd[k]
        torch.save(ckpt, patched); print("patched LAION-CLAP, removed", removed, flush=True)


def main():
    ap = C.base_parser("megami"); ap.add_argument("--stems-tool", default="htdemucs-4"); ap.add_argument("--T", type=int, default=100)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    repo = Path(a.code_root) / "MEGAMI"; mroot = Path(a.model_root)
    stems = C.stems_of(a.pod_out, a.song_id, a.stems_tool)
    if len(stems) < 2: raise SystemExit(f"need {a.stems_tool} stems for {a.song_id}")
    ref = C.info(a.song)
    if ref["seconds"] < 12: raise SystemExit("MEGAMI needs at least 11.9 s of audio")
    dry = out / "_dry"; shutil.rmtree(dry, ignore_errors=True); dry.mkdir()
    for n, p in stems.items(): shutil.copyfile(p, dry / f"{n}.wav")
    prepare_checkpoints(repo, mroot)
    os.chdir(repo); sys.path.insert(0, str(repo))
    import torch
    from omegaconf import OmegaConf
    from inference.inference import Inference
    torch.manual_seed(0)
    T = 10 if a.smoke else a.T
    inf = Inference(method_args=OmegaConf.create({"FxGenerator_code": "public", "FxProcessor_code": "public", "T": T, "Schurn": 10, "cfg_scale": 1.0}))
    order = [Path(f).stem for f in glob.glob(os.path.join(str(dry), "*.wav"))]  # same glob MEGAMI does, same order
    cap = {}
    orig = inf.apply_effects
    def capture(x, z):
        y = orig(x, z); cap["y"] = y.detach().float().cpu().numpy(); return y
    inf.apply_effects = capture
    t0 = time.time()
    inf.run_inference_single_song(directory=str(dry), num_samples=1, exp_name="bakeoff")
    own = dry / "bakeoff" / "MEGAMI_inference_sample0.wav"
    if "y" not in cap or not own.exists(): raise SystemExit("MEGAMI produced no output")
    y = cap["y"]  # (N, 2, L) at 44.1k
    mix = y.sum(axis=0).T
    peak = float(np.abs(mix).max()) or 1.0
    mix = mix * (0.891 / peak)  # -1 dBFS peak, same idea as MEGAMI's own peak normalisation
    C.write_wav(out / "mix_megami.wav", C.conform(mix.astype(np.float32), 44100, ref), ref["sr"])
    shutil.copyfile(own, out / "megami_own_44k_16bit.wav")
    tracks, notes = [], []
    if y.shape[0] == len(order):
        for i, n in enumerate(order):
            wet = C.conform((y[i].T * (0.891 / peak)).astype(np.float32), 44100, ref)
            C.write_wav(out / "stems_processed" / f"{n}.wav", wet, ref["sr"])
            dx, _ = C.load(stems[n])
            tracks.append(IM.implied_track(dx, wet, ref["sr"], TRACK.get(n, "other")))
    else:
        notes.append(f"MEGAMI dropped {len(order) - y.shape[0]} silent part(s); per-part settings not computed")
    C.write_json(out / "settings_raw.json", {"T": T, "Schurn": 10, "cfg_scale": 1.0, "parts_in_order": order, "peak_scale": 0.891 / peak,
                                            "seconds": round(time.time() - t0, 1), "notes": notes})
    ST.write(out / "soundtrap_settings.json", ST.doc(a.song_id, "megami", tracks, {"settings_kind": "implied (measured)", "notes": notes}))
    shutil.rmtree(dry, ignore_errors=True)


if __name__ == "__main__":
    main()
