#!/usr/bin/env python3
"""Copy the most useful outputs for a song into a single delivery folder."""
from __future__ import annotations
import argparse, json, shutil
from pathlib import Path

AUDIO_EXT = {".wav", ".flac", ".mp3", ".ogg", ".m4a"}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song-dir", required=True)
    ap.add_argument("--song", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--model-root", default="")
    ap.add_argument("--code-root", default="")
    args = ap.parse_args()
    song_dir = Path(args.song_dir)
    dest = Path(args.out) if args.out else song_dir / "bounce"
    dest.mkdir(parents=True, exist_ok=True)
    copied = []
    for tool_dir in sorted(p for p in song_dir.iterdir() if p.is_dir() and p.name != "bounce"):
        slot = dest / tool_dir.name
        for p in tool_dir.rglob("*"):
            if p.is_file() and p.suffix.lower() in AUDIO_EXT | {".json", ".txt", ".md", ".csv"}:
                slot.mkdir(parents=True, exist_ok=True)
                target = slot / p.name
                if not target.exists():
                    shutil.copy2(p, target)
                    copied.append(str(target))
    (dest / "bounce_index.json").write_text(json.dumps({"copied": copied, "count": len(copied)}, indent=2))
    print(f"packaged {len(copied)} files into {dest}")

if __name__ == "__main__":
    main()
