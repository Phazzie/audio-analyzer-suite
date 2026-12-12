#!/usr/bin/env python3
"""Lyric timing (whisperx venv): words and lines with start/end times, from the lead-vocal stem.
Input, first that exists: karaoke:lead_vocal, bs-roformer:vocals, htdemucs-4:vocals (recorded in lyrics.json).
Transcribes with faster-whisper large-v3 (pre-downloaded to $MODEL_ROOT/hf/Systran/faster-whisper-large-v3), then
WhisperX forced alignment (wav2vec2) for word times. Writes lyrics.json, lyrics_lines.lrc, lyrics_words.tsv.
A song with no singing gives zero words; that is reported, not hidden."""
import glob, os, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import base_parser, load, resample, say, stems_of, write_json


def lrc_time(t):
    m = int(t // 60); s = t - 60 * m
    return f"[{m:02d}:{s:05.2f}]"


def main():
    ap = base_parser("whisperx lyric timing"); ap.add_argument("--model", default="")
    ap.add_argument("--language", default="")
    a = ap.parse_args()
    import torch
    for p in glob.glob(os.path.join(sys.prefix, "lib", "python3*", "site-packages", "nvidia", "*", "lib")):
        os.environ["LD_LIBRARY_PATH"] = p + ":" + os.environ.get("LD_LIBRARY_PATH", "")   # cuDNN for ctranslate2
    import whisperx
    src = None
    for tool, stem in (("karaoke", "lead_vocal"), ("bs-roformer", "vocals"), ("htdemucs-4", "vocals")):
        st = stems_of(a.pod_out, a.song_id, tool)
        if stem in st: src = (f"{tool}:{stem}", st[stem]); break
    if src is None: raise SystemExit("no vocal stem found (karaoke / bs-roformer / htdemucs-4 all missing)")
    x, sr = load(src[1]); mono = resample(x.mean(axis=1, keepdims=True), sr, 16000)[:, 0].astype(np.float32)
    cuda = torch.cuda.is_available(); dev = "cuda" if cuda else "cpu"
    model_dir = a.model or str(Path(a.model_root) / "hf" / "Systran" / "faster-whisper-large-v3")
    if not Path(model_dir).exists() and not a.model: raise SystemExit(f"whisper model missing: {model_dir}")
    say(f"input {src[0]} ({len(mono)/16000:.1f}s), model {model_dir}, device {dev}")
    m = whisperx.load_model(model_dir, dev, compute_type="float16" if cuda else "int8",
                            language=a.language or None)
    res = m.transcribe(mono, batch_size=16 if cuda else 4)
    lang = res.get("language") or a.language or "en"
    words_ok = True; err = None
    try:
        am, meta = whisperx.load_align_model(language_code=lang, device=dev, model_dir=str(Path(a.model_root) / "whisperx-align"))
        res = whisperx.align(res["segments"], am, meta, mono, dev, return_char_alignments=False)
    except Exception as e:   # alignment model missing for a language: keep line times, say so
        words_ok = False; err = repr(e)
    segs = []; words = []
    for s in res.get("segments", []):
        ws = [{"word": w.get("word", "").strip(), "start": w.get("start"), "end": w.get("end"), "score": w.get("score")}
              for w in s.get("words", []) or []]
        segs.append({"start": s.get("start"), "end": s.get("end"), "text": s.get("text", "").strip(), "words": ws})
        words += [w for w in ws if w["start"] is not None]
    out = Path(a.out)
    write_json(out / "lyrics.json", {"input": src[0], "input_file": str(src[1]), "language": lang, "lines": segs,
                                     "words": words, "word_alignment": words_ok, "alignment_error": err,
                                     "model": model_dir, "device": dev,
                                     "note": "lines = Whisper segments (phrases); words = forced-aligned times"})
    (out / "lyrics_lines.lrc").write_text("".join(f"{lrc_time(s['start'] or 0)}{s['text']}\n" for s in segs))
    (out / "lyrics_words.tsv").write_text("start\tend\tword\n" + "".join(f"{w['start']:.3f}\t{(w['end'] or w['start']):.3f}\t{w['word']}\n" for w in words))
    say(f"language {lang}: {len(segs)} lines, {len(words)} timed words")


if __name__ == "__main__":
    main()
