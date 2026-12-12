#!/usr/bin/env python3
"""audio-separator wrapper (BS-RoFormer, Mel-RoFormer, karaoke).
 --model <checkpoint file name>   (pre-placed in $MODEL_ROOT/audio-separator by the download lane)
 --map "Vocals=vocals,Instrumental=instrumental"   which output becomes which stem name
 --input-from <tool>:<stem>       split another tool's stem instead of the song (karaoke runs on bs-roformer:vocals)
Raw output is WAV at the source rate with normalization off (threshold 1.0); then tools/stems.py conforms length,
bit depth and level, and checks that the stems add back up to what was split."""
import re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import base_parser, info, say, stems_of
from stems import finalize_stems


def main():
    ap = base_parser("audio-separator wrapper")
    ap.add_argument("--model", required=True); ap.add_argument("--map", required=True)
    ap.add_argument("--input-from", default="")
    a = ap.parse_args()
    out = Path(a.out); raw = out / "_raw"; raw.mkdir(parents=True, exist_ok=True)
    src = Path(a.song)
    if a.input_from:
        tool, stem = a.input_from.split(":")
        st = stems_of(a.pod_out, a.song_id, tool)
        if stem not in st: raise SystemExit(f"input {a.input_from} not found (did {tool} succeed?)")
        src = st[stem]
    ref = info(src)
    from audio_separator.separator import Separator
    sep = Separator(model_file_dir=str(Path(a.model_root) / "audio-separator"), output_dir=str(raw), output_format="WAV",
                    normalization_threshold=1.0, sample_rate=ref["sr"], use_soundfile=True)
    sep.load_model(model_filename=a.model)
    files = sep.separate(str(src))
    files = [Path(f) if Path(f).is_absolute() else raw / f for f in files]
    say("raw outputs:", [f.name for f in files])
    mapping = dict(kv.split("=") for kv in a.map.split(","))
    got = {}
    for f in files:
        m = re.search(r"\(([^)]+)\)", f.name)
        label = m.group(1) if m else ""
        for k, v in mapping.items():
            if label.lower() == k.lower(): got[v] = f
    if set(got) != set(mapping.values()):
        raise SystemExit(f"could not map outputs {[f.name for f in files]} with {mapping}")
    finalize_stems(got, src, out, Path(__file__).stem + ":" + a.model, sum_names=list(mapping.values()),
                   extra={"model": a.model, "split_input": str(src)})


if __name__ == "__main__":
    main()
