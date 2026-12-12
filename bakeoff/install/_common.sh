#!/usr/bin/env bash
# Shared helpers for install/venv_*.sh. Sourced, never run. No subshell tricks: VENV is a plain global.
# Every script: fails loudly (set -e), never "|| true" on a real install step, ends with an import gate.
set -euo pipefail
: "${VENV_ROOT:?VENV_ROOT not set}" "${CODE_ROOT:?CODE_ROOT not set}" "${MODEL_ROOT:?MODEL_ROOT not set}"
# GPU pods: cu128 wheels (they run on A6000/A40 sm_86, 4090 sm_89, A100 sm_80 and Blackwell sm_120).
# Box CPU test: TORCH_INDEX=https://download.pytorch.org/whl/cpu
TORCH_INDEX=${TORCH_INDEX:-https://download.pytorch.org/whl/cu128}
TORCH_VER=${TORCH_VER:-2.8.0}; TORCHAUDIO_VER=${TORCHAUDIO_VER:-2.8.0}
CPU_ONLY=${CPU_ONLY:-0}
export UV_HTTP_TIMEOUT=${UV_HTTP_TIMEOUT:-300} UV_CACHE_DIR=${UV_CACHE_DIR:-/workspace/bk/uv-cache} UV_PYTHON_INSTALL_DIR=${UV_PYTHON_INSTALL_DIR:-/workspace/bk/uv-python}
command -v uv >/dev/null 2>&1 || { echo "FATAL: uv not on PATH (boot.sh installs it before any venv script)"; exit 3; }
say() { echo "$(date +%H:%M:%S) [$(basename "$0")] $*"; }

mkvenv() {   # mkvenv <name> <python version>  -> sets global VENV
  VENV="$VENV_ROOT/$1"
  rm -rf "$VENV"
  uv venv -q --python "$2" --seed "$VENV"
  say "venv $VENV python $("$VENV/bin/python" -c 'import platform;print(platform.python_version())')"
}
pipi() { uv pip install --python "$VENV/bin/python" "$@"; }
torch_install() {  # torch_install [extra pkgs...]  uses TORCH_VER/TORCHAUDIO_VER from the environment
  pipi --index-url "$TORCH_INDEX" "torch==$TORCH_VER" "torchaudio==$TORCHAUDIO_VER" "$@"
}
need_code() { [[ -d "$CODE_ROOT/$1" ]] || { echo "FATAL: code repo $1 missing at $CODE_ROOT/$1 (download lane failed or not finished)"; exit 5; }; }
gate() { say "gate: $1"; "$VENV/bin/python" -c "$1" || { echo "FATAL: import gate failed: $1"; exit 4; }; }
finish() {
  uv pip check --python "$VENV/bin/python" || say "WARN: uv pip check reports conflicts (listed above); the import gate decides"
  "$VENV/bin/python" -c "import torch;print('torch',torch.__version__,'cuda',torch.version.cuda)" 2>/dev/null || say "(no torch in this venv)"
  say "VENV_OK $VENV"
}
