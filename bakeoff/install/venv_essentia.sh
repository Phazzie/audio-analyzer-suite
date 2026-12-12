#!/usr/bin/env bash
# essentia: essentia-tensorflow (key with several profiles + Discogs-EffNet tag models). Only this package, never
# plain "essentia" in the same venv. The cp311 build is a pre-release, hence --prerelease=allow.
source "$(dirname "$0")/_common.sh"
mkvenv essentia 3.11
pipi --prerelease=allow "essentia-tensorflow==2.1b6.dev1389" "numpy<2" "soundfile==0.13.1" "soxr==0.5.0.post1"
gate "import essentia, essentia.standard as es; es.TensorflowPredictEffnetDiscogs; es.KeyExtractor; print('essentia', essentia.__version__)"
finish
