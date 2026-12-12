#!/usr/bin/env python3
import argparse, json, sys
from pathlib import Path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model-root", default="")
    ap.add_argument("--code-root", default="")
    ap.add_argument("--weights", default="")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    try:
        import stemfx
        kwargs = {}
        weights = Path(args.weights) if args.weights else None
        ckpt = None
        if weights and weights.exists():
            cand = list(weights.rglob("best_checkpoint.pt"))
            if cand:
                ckpt = cand[0]
        model = stemfx.load(checkpoint=str(ckpt)) if ckpt and "checkpoint" in stemfx.load.__code__.co_varnames else stemfx.load()
        result = model(args.song) if callable(model) else None
        # Best-effort: if the result is audio or a dict of audios, save what we can.
        saved = []
        if isinstance(result, dict):
            import torch, torchaudio
            for k, v in result.items():
                if hasattr(v, "cpu"):
                    path = out / f"{k}.wav"
                    wav = v.cpu()
                    if wav.dim() == 1:
                        wav = wav.unsqueeze(0)
                    torchaudio.save(str(path), wav, 44100)
                    saved.append(str(path))
        (out / "settings.json").write_text(json.dumps({"checkpoint": str(ckpt) if ckpt else "stemfx.load() default", "saved": saved}, indent=2))
        print("stemfx finished", saved)
    except Exception as e:
        print("stemfx failed:", e, file=sys.stderr)
        (out / "settings.json").write_text(json.dumps({"error": str(e)}, indent=2))
        sys.exit(1)

if __name__ == "__main__":
    main()
