#!/usr/bin/env bash
# megami: Python 3.13 (requirements pin audioop-lts, which needs 3.13). The frozen file pins torch 2.7.0 + CUDA 12.6
# libraries; those lines are replaced with torch 2.7.0 from $TORCH_INDEX (cu128 has 2.7.0), the rest installed as pinned.
source "$(dirname "$0")/_common.sh"
need_code MEGAMI
mkvenv megami 3.13
grep -vE '^(torch|torchaudio|torchvision|triton|nvidia-[a-z0-9-]+)==' "$CODE_ROOT/MEGAMI/requirements.txt" > "$VENV/req_filtered.txt"
pipi -r "$VENV/req_filtered.txt" "torch==2.7.0" "torchaudio==2.7.0" --extra-index-url "$TORCH_INDEX" --index-strategy unsafe-best-match
cd "$CODE_ROOT/MEGAMI"
gate "import sys; sys.path.insert(0, '$CODE_ROOT/MEGAMI'); import os; os.chdir('$CODE_ROOT/MEGAMI'); from inference.inference import Inference; print('megami ok')"
finish
