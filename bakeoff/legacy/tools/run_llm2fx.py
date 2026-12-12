#!/usr/bin/env python3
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
    (out / "settings.json").write_text(json.dumps({
        "status": "needs_language_model",
        "reason": "LLM2Fx is a method that drives effects with a language model. Clone is at $CODE_ROOT/LLM2Fx. Pair it with a local bake-off listener before a real run.",
        "code": str(Path(args.code_root) / "LLM2Fx"),
    }, indent=2))
    print("LLM2Fx needs a paired language model; see settings.json", file=sys.stderr)
    sys.exit(2)

if __name__ == "__main__":
    main()
