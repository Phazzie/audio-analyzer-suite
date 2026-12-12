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
    try:
        from beat_this.inference import File2Beats
    except Exception as e:
        print("beat_this import failed:", e, file=sys.stderr)
        sys.exit(2)
    model = File2Beats(checkpoint_path="final0", device="cuda", dbn=False)
    beats = model(args.song)
    # beats may be a numpy array of times in seconds
    times = [float(x) for x in (beats.tolist() if hasattr(beats, "tolist") else list(beats))]
    (out / "beats.json").write_text(json.dumps({"beats_seconds": times, "count": len(times)}, indent=2))
    (out / "beats.txt").write_text("\n".join(f"{t:.5f}" for t in times) + ("\n" if times else ""))
    print(f"wrote {len(times)} beats")

if __name__ == "__main__":
    main()
