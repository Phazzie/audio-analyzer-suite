#!/usr/bin/env bash
# lite: no torch. Loudness/true peak/LRA, librosa features, band energy, stem conform + sum check, song map,
# loudness-matched copies, Soundtrap settings files, input prep, asset downloads (huggingface_hub + hf_xet). Used on every pod.
source "$(dirname "$0")/_common.sh"
mkvenv lite 3.11
pipi "numpy==2.2.6" "scipy==1.15.3" "soundfile==0.13.1" "soxr==0.5.0.post1" "pyloudnorm==0.1.1" "librosa==0.11.0" "huggingface_hub==2.6.0" "hf_xet==1.8.2"
gate "import numpy, scipy, soundfile, soxr, pyloudnorm, librosa, huggingface_hub, hf_xet; print('lite ok', soundfile.__libsndfile_version__)"
finish
