#!/usr/bin/env python3
"""Turn per-tool JSON reports for one song into a simple click-through checklist."""
from __future__ import annotations
import argparse, json
from pathlib import Path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song-dir", required=True, help="out/<song>/ folder")
    ap.add_argument("--song", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--model-root", default="")
    ap.add_argument("--code-root", default="")
    args = ap.parse_args()
    song_dir = Path(args.song_dir)
    out = Path(args.out) if args.out else song_dir / "checklist"
    out.mkdir(parents=True, exist_ok=True)
    items = []
    for tool_dir in sorted(p for p in song_dir.iterdir() if p.is_dir() and p.name != "checklist"):
        reports = list(tool_dir.glob("*.json")) + list(tool_dir.glob("report.txt"))
        items.append({
            "tool": tool_dir.name,
            "files": [str(p) for p in reports],
            "done": any(p.stat().st_size > 0 for p in tool_dir.glob("*") if p.is_file()),
        })
    (out / "checklist.json").write_text(json.dumps({"song_dir": str(song_dir), "items": items}, indent=2))
    lines = ["# Bake-off checklist", "", f"Song folder: {song_dir}", ""]
    for it in items:
        mark = "[x]" if it["done"] else "[ ]"
        lines.append(f"- {mark} {it['tool']}")
    (out / "checklist.md").write_text("\n".join(lines) + "\n")
    print("wrote", out / "checklist.md")

if __name__ == "__main__":
    main()
