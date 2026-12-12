#!/usr/bin/env python3
import argparse, json, subprocess, sys
from pathlib import Path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model-root", default="")
    ap.add_argument("--code-root", default="")
    ap.add_argument("--ref", default="")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    code = Path(args.code_root) / "st-ito"
    script = code / "scripts" / "run_optim.py"
    if args.ref:
        if not script.exists():
            print("st-ito run_optim.py not found", file=sys.stderr)
            sys.exit(2)
        cmd = [sys.executable, str(script), args.song, "--target", args.ref,
               "--algorithm", "es", "--effect-type", "dsp", "--dropout", "0.0",
               "--max-iters", "25", "--metric", "param"]
        r = subprocess.run(cmd, cwd=str(out))
        sys.exit(r.returncode)
    # No reference: extract embeddings only and mark partial.
    try:
        import torch, torchaudio
        from st_ito.utils import load_param_model, get_param_embeds
        model = load_param_model(use_gpu=torch.cuda.is_available())
        audio, sr = torchaudio.load(args.song)
        audio = audio.unsqueeze(0)
        embed_dict = get_param_embeds(audio, model, sr)
        serial = {k: list(v.shape) for k, v in embed_dict.items()}
        (out / "embeddings.json").write_text(json.dumps(serial, indent=2))
        (out / "report.txt").write_text(
            "ST-ITO style transfer needs a reference mix. None was provided, "
            "so only embeddings were extracted. Re-run with --reference to do the full job.\n"
        )
        print("partial: embeddings only")
    except Exception as e:
        (out / "settings.json").write_text(json.dumps({"error": str(e), "partial": True, "need": "reference mix"}, indent=2))
        print("st-ito partial failed:", e, file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
