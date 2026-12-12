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
        import essentia.standard as es
    except Exception as e:
        (out / "settings.json").write_text(json.dumps({"skipped": True, "reason": f"essentia import failed: {e}"} , indent=2))
        print("essentia import failed:", e, file=sys.stderr)
        sys.exit(2)
    audio = es.MonoLoader(filename=args.song)()
    duration = len(audio) / 44100.0
    try:
        loudness = float(es.Loudness()(audio))
    except Exception:
        loudness = None
    try:
        bpm, _, _, _, _ = es.RhythmExtractor2013()(audio)
        bpm = float(bpm)
    except Exception:
        bpm = None
    report = {"duration_seconds_approx": round(duration, 3), "loudness": loudness, "tempo_bpm": bpm}
    (out / "essentia.json").write_text(json.dumps(report, indent=2))
    (out / "report.txt").write_text(json.dumps(report, indent=2) + "\n")
    print("wrote", out / "essentia.json")

if __name__ == "__main__":
    main()
