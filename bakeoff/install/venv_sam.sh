#!/usr/bin/env bash
# sam: SAM-Audio (text-prompted separation). Gated on HF: installed only when SAM_ENABLED=1 (box checked access).
source "$(dirname "$0")/_common.sh"
if [[ "${SAM_ENABLED:-0}" != 1 ]]; then echo "SKIP: SAM_ENABLED!=1 (HF license not accepted for facebook/sam-audio-large)"; exit 10; fi
need_code sam-audio
mkvenv sam 3.11
torch_install "torchvision==0.23.0"
pipi --extra-index-url "$TORCH_INDEX" --index-strategy unsafe-best-match "$CODE_ROOT/sam-audio" "soundfile==0.13.1"
gate "import torch; from sam_audio import SAMAudio, SAMAudioProcessor; print('sam ok torch', torch.__version__)"
finish
