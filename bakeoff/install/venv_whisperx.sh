#!/usr/bin/env bash
# whisperx: word/line lyric timing on the lead-vocal stem (faster-whisper large-v3 + wav2vec2 alignment).
source "$(dirname "$0")/_common.sh"
mkvenv whisperx 3.11
pipi --extra-index-url "$TORCH_INDEX" --index-strategy unsafe-best-match "whisperx==3.8.6" "soundfile==0.13.1" "soxr==0.5.0.post1"
gate "import whisperx, faster_whisper, ctranslate2; print('whisperx ok, ctranslate2', ctranslate2.__version__)"
finish
