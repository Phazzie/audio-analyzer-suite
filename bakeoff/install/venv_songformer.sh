#!/usr/bin/env bash
# songformer: song sections (intro/verse/chorus...). Upstream pins torch 2.4.0 + numpy 1.25 -> Python 3.10, own venv.
# UI/logging extras (gradio, wandb, tensorboard, seaborn, gpustat, PyPDF2, blessed, triton pin) are dropped.
source "$(dirname "$0")/_common.sh"
need_code SongFormer
SF_TORCH_INDEX=${SF_TORCH_INDEX:-https://download.pytorch.org/whl/cu124}
[[ $CPU_ONLY == 1 ]] && SF_TORCH_INDEX=$TORCH_INDEX
mkvenv songformer 3.10
pipi --index-url "$SF_TORCH_INDEX" "torch==2.4.0" "torchaudio==2.4.0"
grep -vE '^(torch|torchaudio|triton|gradio|wandb|tensorboard|seaborn|gpustat|PyPDF2|blessed|modelscope)([=<> ]|$)' \
  "$CODE_ROOT/SongFormer/requirements.txt" | sed 's/#.*//' | grep -v '^\s*$' > "$VENV/req_filtered.txt"
pipi -r "$VENV/req_filtered.txt" "torch==2.4.0" "torchaudio==2.4.0" --extra-index-url "$SF_TORCH_INDEX" --index-strategy unsafe-best-match
cd "$CODE_ROOT/SongFormer/src/SongFormer"
PYTHONPATH="../third_party:${PYTHONPATH:-}" "$VENV/bin/python" -c "import sys; sys.path.insert(0,'.'); import muq, musicfm; print('songformer deps ok')" \
  || { echo "FATAL: SongFormer third_party import failed (submodules missing?)"; exit 4; }
finish
