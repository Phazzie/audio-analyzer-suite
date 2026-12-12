#!/usr/bin/env python3
"""Run official Text2FX on one song and save knob numbers plus processed audio."""
from __future__ import annotations
import argparse, json, subprocess, sys
from pathlib import Path

# Plain-language prompts that map to simple editor knobs (tone / space).
PROMPTS = [
    "warm",
    "clear and upfront",
    "less muddy, more present",
]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model-root", default="")
    ap.add_argument("--code-root", default="")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "settings.json").write_text(json.dumps({
        "method": "official Text2FX (anniejchu/text2fx)",
        "clap": "Microsoft CLAP 2023",
        "prompts": PROMPTS,
        "fx_chain": "eq",
        "n_iters": 600,
        "criterion": "cosine-sim",
        "note": "This searches for tone (EQ) knob numbers that match each text phrase. It does not train a new model.",
    }, indent=2))
    rc = 0
    for i, prompt in enumerate(PROMPTS, 1):
        dest = out / f"prompt_{i}"
        dest.mkdir(exist_ok=True)
        cmd = [
            sys.executable, "-m", "text2fx.apply", args.song, "eq", prompt,
            "--export_dir", str(dest),
            "--learning_rate", "0.01",
            "--params_init_type", "random",
            "--n_iters", "600",
            "--criterion", "cosine-sim",
        ]
        print("running", cmd, flush=True)
        r = subprocess.run(cmd)
        if r.returncode != 0:
            rc = r.returncode
    sys.exit(rc)

if __name__ == "__main__":
    main()
