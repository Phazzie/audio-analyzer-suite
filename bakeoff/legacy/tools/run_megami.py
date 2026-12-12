#!/usr/bin/env python3
import argparse, json, subprocess, sys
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
    code = Path(args.code_root) / "MEGAMI"
    weights = Path(args.weights) if args.weights else Path(args.model_root) / "megami"
    # Discover an official inference entry point if present.
    candidates = [
        code / "inference.py",
        code / "scripts" / "inference.py",
        code / "infer.py",
    ]
    script = next((c for c in candidates if c.exists()), None)
    if script is None:
        # search briefly
        if code.exists():
            found = list(code.rglob("*infer*.py"))
            script = found[0] if found else None
    if script is None:
        (out / "settings.json").write_text(json.dumps({
            "error": "MEGAMI inference script not found after clone. Weights are in place; inspect the repo and rerun.",
            "weights": str(weights),
            "code": str(code),
        }, indent=2))
        print("MEGAMI inference script not found", file=sys.stderr)
        sys.exit(2)
    cmd = [sys.executable, str(script), "--input", args.song, "--output", str(out),
           "--fxgenerator", str(weights / "FxGenerator_public.pt"),
           "--fxprocessor", str(weights / "FxProcessor_public.pt"),
           "--clap", str(weights / "CLAP_DA_public.pt")]
    print("trying", cmd)
    r = subprocess.run(cmd)
    if r.returncode != 0:
        # leave logs to stdout; still try a shorter flag set
        r = subprocess.run([sys.executable, str(script), args.song, str(out)])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
