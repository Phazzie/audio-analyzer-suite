#!/usr/bin/env python3
import argparse, json, subprocess, sys
from pathlib import Path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--song", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model-root", default="")
    ap.add_argument("--code-root", default="")
    ap.add_argument("--ref", default="")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    code = Path(args.code_root) / "FxNorm-automix"
    inf = code / "automix" / "inference.py"
    sh = code / "scripts" / "inference.sh"
    if not inf.exists() and not sh.exists():
        print("FxNorm inference entry not found", file=sys.stderr)
        sys.exit(2)
    # FxNorm typically wants stems. If a sibling split folder exists, prefer Demucs 4-part.
    stems = None
    song_root = out.parent
    for name in ("htdemucs-4", "bs-roformer", "htdemucs-6"):
        d = song_root / name
        if d.exists() and any(d.rglob("*.wav")):
            stems = d
            break
    (out / "settings.json").write_text(json.dumps({"code": str(code), "stems_from": str(stems) if stems else None}, indent=2))
    if inf.exists():
        cmd = [sys.executable, str(inf)]
        # Do not invent flags; print help if the default invocation fails.
        r = subprocess.run(cmd + ["-h"], capture_output=True, text=True)
        Path(out / "help.txt").write_text((r.stdout or "") + (r.stderr or ""))
        cmd2 = [sys.executable, str(inf), "--input", args.song, "--output", str(out)]
        r2 = subprocess.run(cmd2)
        sys.exit(r2.returncode)
    r = subprocess.run(["bash", str(sh)])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
