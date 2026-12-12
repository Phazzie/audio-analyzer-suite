# Source this to set MODEL_ROOT / CODE_ROOT / VENV_ROOT / OUT_ROOT / UV_CACHE_DIR.
# Uses a mounted /runpod-volume if present, otherwise local /workspace disk.
if [ -z "${DATA_ROOT:-}" ]; then
  if [ -d /runpod-volume ]; then
    DATA_ROOT=/runpod-volume
  else
    DATA_ROOT=/workspace
  fi
fi
export DATA_ROOT
export MODEL_ROOT="${MODEL_ROOT:-$DATA_ROOT/models}"
export CODE_ROOT="${CODE_ROOT:-$DATA_ROOT/code}"
export VENV_ROOT="${VENV_ROOT:-$DATA_ROOT/venvs}"
export OUT_ROOT="${OUT_ROOT:-$DATA_ROOT/out}"
export UV_CACHE_DIR="${UV_CACHE_DIR:-$DATA_ROOT/uv-cache}"
export BOOTSTRAP_VENV="${BOOTSTRAP_VENV:-$VENV_ROOT/bootstrap}"
