#!/usr/bin/env bash
# step2: Step-Audio-2-mini through the Step-Audio2 repo's StepAudio2Base (card: transformers==4.49.0).
source "$(dirname "$0")/_common.sh"
need_code Step-Audio2
mkvenv step2 3.11
torch_install
pipi "transformers==4.49.0" "accelerate" "librosa==0.11.0" "soundfile==0.13.1" "numpy<2.3"
gate "import sys; sys.path.insert(0, '$CODE_ROOT/Step-Audio2'); from stepaudio2 import StepAudio2Base; print('step2 ok')"
finish
