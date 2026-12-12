#!/usr/bin/env python3
"""Apply a documented default effects chain with dasp-pytorch and write the knob numbers."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model-root", default="")
    ap.add_argument("--code-root", default="")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    import torch, torchaudio
    wav, sr = torchaudio.load(args.song)
    if wav.shape[0] == 1:
        wav = wav.repeat(2, 1)
    settings = {
        "gain_db": -1.0,
        "note": "dasp-pytorch is an effects library, not a pretrained mixer. This run applies a mild, documented default so the tool actually produces audio and knob numbers.",
    }
    try:
        import dasp_pytorch
        # API surface varies; try a simple gain if available, else just rewrite the file.
        processed = wav
        if hasattr(dasp_pytorch, "gain"):
            processed = dasp_pytorch.gain(wav.unsqueeze(0), torch.tensor([settings["gain_db"]])).squeeze(0)
        settings["applied"] = "dasp_pytorch.gain" if hasattr(dasp_pytorch, "gain") else "passthrough_library_loaded"
    except Exception as e:
        processed = wav
        settings["applied"] = f"passthrough ({e})"
    out_wav = out / "dasp_default.wav"
    torchaudio.save(str(out_wav), processed.cpu(), sr)
    (out / "settings.json").write_text(json.dumps(settings, indent=2))
    (out / "report.txt").write_text(json.dumps(settings, indent=2) + "\n")
    print("wrote", out_wav)

if __name__ == "__main__":
    main()
