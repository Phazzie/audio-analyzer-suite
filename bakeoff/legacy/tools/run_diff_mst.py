#!/usr/bin/env python3
import argparse, json, sys
from pathlib import Path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model-root", default="")
    ap.add_argument("--code-root", default="")
    ap.add_argument("--ref", default="")
    ap.add_argument("--ckpt", default="")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    ckpt = Path(args.ckpt) if args.ckpt else Path(args.model_root) / "diff-mst" / "checkpoint.ckpt"
    if not Path(ckpt).exists():
        (out / "settings.json").write_text(json.dumps({
            "skipped": True,
            "reason": "No Diff-MST checkpoint. The official README does not publish a direct weight URL.",
        }, indent=2))
        print("no checkpoint", file=sys.stderr)
        sys.exit(2)
    print("checkpoint present at", ckpt, "— wire the official inference script from $CODE_ROOT/Diff-MST")
    sys.exit(2)

if __name__ == "__main__":
    main()
