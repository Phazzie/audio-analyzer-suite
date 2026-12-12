#!/usr/bin/env bash
# split: audio-separator (BS-RoFormer, Mel-RoFormer, karaoke). Output is conformed afterwards by tools/stem_conform.py.
source "$(dirname "$0")/_common.sh"
mkvenv split 3.11
torch_install
EXTRA=gpu; [[ $CPU_ONLY == 1 ]] && EXTRA=cpu
pipi "audio-separator[$EXTRA]==0.49.1" "soundfile==0.13.1"
gate "import audio_separator.separator as s; print('audio-separator ok')"
"$VENV/bin/audio-separator" --version
finish
