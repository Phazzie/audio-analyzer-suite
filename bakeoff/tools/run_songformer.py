#!/usr/bin/env python3
"""SongFormer (songformer venv): song sections (intro, verse, chorus, bridge, ...) with start/end times.
Runs upstream infer/infer.py from src/SongFormer with PYTHONPATH=../third_party, an .scp list file, and the
SongFormer checkpoint + config, exactly as src/SongFormer/infer.sh does. Checkpoints (ckpts/SongFormer.safetensors,
ckpts/MusicFM/*) are fetched by the download lane (utils/fetch_pretrained.py); MuQ comes from HF on first load."""
import json, os, shutil, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import base_parser, say, write_json


def main():
    a = base_parser("songformer").parse_args()
    root = Path(a.code_root) / "SongFormer" / "src" / "SongFormer"
    if not (root / "ckpts" / "SongFormer.safetensors").exists():
        say("checkpoints missing, running utils/fetch_pretrained.py")
        subprocess.run([sys.executable, "utils/fetch_pretrained.py"], cwd=root, check=True)
    out = Path(a.out); work = out / "_work"; res_dir = work / "result"
    work.mkdir(parents=True, exist_ok=True)
    stem = Path(a.song).stem
    scp = work / "songs.scp"; scp.write_text(str(Path(a.song).resolve()) + "\n")
    if (res_dir / f"{stem}.json").exists(): (res_dir / f"{stem}.json").unlink()
    env = dict(os.environ, PYTHONPATH="../third_party:" + os.environ.get("PYTHONPATH", ""))
    gpus = "1"   # infer.py always uses cuda:<rank>; it cannot run on CPU
    cmd = [sys.executable, "infer/infer.py", "-i", str(scp), "-o", str(res_dir), "--model", "SongFormer",
           "--checkpoint", "SongFormer.safetensors", "--config_path", "SongFormer.yaml", "-gn", gpus, "-tn", "1"]
    say("$", " ".join(cmd)); subprocess.run(cmd, cwd=root, env=env, check=True)
    got = res_dir / f"{stem}.json"
    if not got.exists(): raise SystemExit(f"SongFormer wrote no {got}; dir has {list(res_dir.glob('*'))}")
    raw = json.loads(got.read_text())
    segs = raw if isinstance(raw, list) else raw.get("segments", raw)
    sections = []
    for s in segs if isinstance(segs, list) else []:
        st = s.get("start", s.get("start_time")); en = s.get("end", s.get("end_time")); lab = s.get("label", s.get("name"))
        if st is not None and en is not None: sections.append({"start_s": float(st), "end_s": float(en), "label": str(lab)})
    write_json(out / "sections.json", {"sections": sections, "raw": raw})
    shutil.copy(got, out / "songformer_raw.json")
    say(f"{len(sections)} sections: {[s['label'] for s in sections]}")
    if not sections: raise SystemExit("SongFormer output parsed to zero sections")


if __name__ == "__main__":
    main()
