#!/usr/bin/env bash
# beat: Beat This! (beats + downbeats). Checkpoint final0 pre-placed by the download lane.
source "$(dirname "$0")/_common.sh"
mkvenv beat 3.11
torch_install
need_code beat_this
pipi "$CODE_ROOT/beat_this" "soundfile==0.13.1" "soxr==0.5.0.post1" "einops" "rotary-embedding-torch" "tqdm"
gate "from beat_this.inference import File2Beats; print('beat_this ok')"
finish
