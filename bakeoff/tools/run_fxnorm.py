#!/usr/bin/env python3
"""FxNorm-automix (fxnorm venv, py3.9, GPU only: its inference.py moves the net to 'cuda').
Input: the mix pod's htdemucs-4 stems, resampled by us to 44.1 kHz 24-bit (the net works at 44.1k; fed 48k it would
treat it as 44.1k). Two fixes applied to a COPY of automix/inference.py (the original repo is untouched):
 - MAX_LENGTH 240 s -> 1800 s (it silently cut songs at 4:00);
 - torch.load(..., weights_only=False) is the default on torch 1.9, nothing to change there.
Called like scripts/inference.sh but without its CUDA_VISIBLE_DEVICES=1. Output conformed back to the source rate.
Settings: none exposed by the model -> implied settings for the full mix (processed vs plain sum of stems)."""
import os, re, shutil, subprocess, sys, time
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C, soundtrap as ST, implied as IM


def main():
    ap = C.base_parser("fxnorm"); ap.add_argument("--stems-tool", default="htdemucs-4")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    repo = Path(a.code_root) / "FxNorm-automix"
    stems = C.stems_of(a.pod_out, a.song_id, a.stems_tool)
    need = ("vocals", "bass", "drums", "other")
    if not all(n in stems for n in need): raise SystemExit(f"need {need} stems from {a.stems_tool}")
    ref = C.info(a.song); work = out / "_work"; shutil.rmtree(work, ignore_errors=True); work.mkdir()
    dry_sum = None; args = []
    for n in need:
        x, sr = C.load(stems[n]); y = C.resample(x, sr, 44100)
        C.write_wav(work / f"{n}.wav", np.clip(y, -1, 1), 44100, subtype="PCM_24"); args += [f"--{n}", str(work / f"{n}.wav")]
        dry_sum = x if dry_sum is None else dry_sum + C.fit_length(x, len(dry_sum))
    src = (repo / "automix" / "inference.py").read_text()
    patched, k = re.subn(r"^MAX_LENGTH\s*=.*$", "MAX_LENGTH = (30 * 60)", src, flags=re.M)
    if k != 1: raise SystemExit("could not find MAX_LENGTH in FxNorm inference.py (repo changed?)")
    (repo / "automix" / "_inference_bakeoff.py").write_text(patched)
    res = repo / "trainings" / "results" / "ours_S_Lb"
    cmd = [sys.executable, "automix/_inference_bakeoff.py", *args, "--output", str(work / "mix.wav"),
           "--training-params", "configs/ISMIR/ours_S_Lb.py", "--nets", str(res / "net_mixture.dump"),
           "--weights", str(res / "current_model_for_mixture.params"), "--features", "trainings/features/features_MUSDB18.npy"]
    t0 = time.time(); print("$", " ".join(cmd), flush=True)
    env = dict(os.environ); env.pop("CUDA_VISIBLE_DEVICES", None)
    r = subprocess.run(cmd, cwd=repo, env=env)
    if r.returncode or not (work / "mix.wav").exists(): raise SystemExit(f"FxNorm failed rc={r.returncode}")
    y, sr = C.load(work / "mix.wav")
    mix = C.conform(y, sr, ref)
    C.write_wav(out / "mix_fxnorm.wav", mix, ref["sr"])
    tr = IM.implied_track(dry_sum, mix, ref["sr"], "full_mix")
    C.write_json(out / "settings_raw.json", {"config": "configs/ISMIR/ours_S_Lb.py", "weights": "ours_S_Lb",
                                            "patched": "MAX_LENGTH 240 -> 1800 s in a copy", "seconds": round(time.time() - t0, 1)})
    ST.write(out / "soundtrap_settings.json", ST.doc(a.song_id, "fxnorm", [tr], {"settings_kind": "implied (measured, whole mix vs plain stem sum)"}))
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
