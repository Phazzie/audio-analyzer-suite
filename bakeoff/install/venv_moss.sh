#!/usr/bin/env bash
# moss: MOSS-Music per its pyproject: Python 3.12, -e ".[torch-runtime]" = torch 2.9.1+cu128, transformers 4.57.1,
# torchcodec 0.9 (needs the ffmpeg libraries boot.sh installs with apt).
source "$(dirname "$0")/_common.sh"
need_code MOSS-Music
mkvenv moss 3.12
pipi --extra-index-url "$TORCH_INDEX" --index-strategy unsafe-best-match -e "$CODE_ROOT/MOSS-Music[torch-runtime]" "soundfile==0.13.1"
gate "import sys; sys.path.insert(0, '$CODE_ROOT/MOSS-Music'); from src.modeling_moss_music import MossMusicModel; from src.processing_moss_music import MossMusicProcessor; print('moss ok')"
finish
