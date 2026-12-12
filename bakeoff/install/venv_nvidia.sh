#!/usr/bin/env bash
# nvidia: Music Flamingo + AF-Next (MusicFlamingoForConditionalGeneration is in transformers 5.x), and LLM2Fx
# (Mistral-7B-Instruct-v0.3 + dasp-pytorch parametric EQ) share this venv.
source "$(dirname "$0")/_common.sh"
mkvenv nvidia 3.11
torch_install
pipi "transformers==5.27.0" "accelerate" "librosa==0.11.0" "soundfile==0.13.1" "soxr==0.5.0.post1" "dasp-pytorch==0.0.1" "sentencepiece" "protobuf"
gate "from transformers import MusicFlamingoForConditionalGeneration, AutoProcessor; import dasp_pytorch; print('nvidia ok')"
finish
