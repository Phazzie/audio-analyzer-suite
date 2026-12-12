#!/usr/bin/env bash
# text2fx: CLAP-guided EQ+compressor search. Python 3.10. Installs only what text2fx imports (its requirements.txt also
# pulls gradio + jupyter, which are not needed), then the package itself with --no-deps.
source "$(dirname "$0")/_common.sh"
need_code text2fx
mkvenv text2fx 3.10
torch_install "torchvision==0.23.0"
pipi --extra-index-url "$TORCH_INDEX" --index-strategy unsafe-best-match \
  "torch==$TORCH_VER" "torchaudio==$TORCHAUDIO_VER" "torchvision==0.23.0" \
  "descript-audiotools @ git+https://github.com/descriptinc/audiotools" "dasp-pytorch==0.0.1" "auraloss" "msclap" "soundfile==0.13.1" "matplotlib"
pipi --no-deps -e "$CODE_ROOT/text2fx"
gate "import text2fx.core as tc, text2fx.apply, dasp_pytorch, msclap; print('text2fx ok')"
finish
