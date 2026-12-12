#!/usr/bin/env bash
# fxnorm: Sony FxNorm-automix. Upstream pins torch==1.9.0 and setuptools==59.5.0 -> Python 3.9, own venv.
# Kept in the run ONLY if this script passes its gate; otherwise the tool is reported "fail:install" and skipped.
source "$(dirname "$0")/_common.sh"
need_code FxNorm-automix
mkvenv fxnorm 3.9
FX_TORCH=${FX_TORCH:-torch==1.9.0+cu111}; [[ $CPU_ONLY == 1 ]] && FX_TORCH="torch==1.9.0+cpu"
pipi --find-links https://download.pytorch.org/whl/torch_stable.html "$FX_TORCH" "numpy<1.24" "setuptools==59.5.0"
grep -vE '^(torch|setuptools)([=<> ]|$)' "$CODE_ROOT/FxNorm-automix/requirements.txt" > "$VENV/req_filtered.txt"
pipi --find-links https://download.pytorch.org/whl/torch_stable.html -r "$VENV/req_filtered.txt" "$FX_TORCH" "numpy<1.24" "setuptools==59.5.0"
pipi --no-deps -e "$CODE_ROOT/FxNorm-automix"
gate "import automix, automix.common_dataprocessing, soxbindings, aubio, pymixconsole; print('fxnorm ok')"
finish
