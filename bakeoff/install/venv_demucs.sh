#!/usr/bin/env bash
# demucs: Hybrid Transformer Demucs v4 (4 stems). Weights pre-placed in $MODEL_ROOT/torch/hub/checkpoints.
source "$(dirname "$0")/_common.sh"
mkvenv demucs 3.11
torch_install
pipi "demucs==4.0.1" "soundfile==0.13.1" "numpy<2.3" "soxr==0.5.0.post1"
gate "import demucs.separate, torchaudio, soxr; print('demucs ok')"
finish
