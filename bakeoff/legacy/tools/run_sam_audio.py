#!/usr/bin/env python3
import argparse, inspect, json, sys
from pathlib import Path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model-root", default="")
    ap.add_argument("--code-root", default="")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    ckpt = Path(args.model_root) / "hf" / "facebook" / "sam-audio-large"
    try:
        import sam_audio  # package name may vary
    except Exception:
        try:
            import samaudio as sam_audio
        except Exception as e:
            print("sam-audio package not importable:", e, file=sys.stderr)
            sys.exit(2)
    (out / "settings.json").write_text(json.dumps({
        "checkpoint_dir": str(ckpt),
        "package": getattr(sam_audio, "__file__", None),
        "note": "Use the official package API once installed. Default text query: vocals.",
    }, indent=2))
    # Best-effort official CLI if present
    print("sam-audio package loaded; inspect official inference API on the pod and save stems to", out)

if __name__ == "__main__":
    main()
