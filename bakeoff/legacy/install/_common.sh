#!/usr/bin/env bash
# Shared helpers for bake-off installs. Source this file.
set -euo pipefail
HERE_COMMON="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../scripts/data_root.sh
source "$HERE_COMMON/../scripts/data_root.sh"
export PYTHON_VERSION="${PYTHON_VERSION:-3.11}"
export TORCH_CUDA="${TORCH_CUDA:-cu124}"
export TORCH_INDEX="${TORCH_INDEX:-https://download.pytorch.org/whl/${TORCH_CUDA}}"
export UV_LINK_MODE="${UV_LINK_MODE:-hardlink}"
mkdir -p "$UV_CACHE_DIR"

need_uv() {
  if ! command -v uv >/dev/null 2>&1; then
    echo "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
  fi
}

make_venv() {
  local name="$1"
  local dir="$VENV_ROOT/$name"
  need_uv
  mkdir -p "$VENV_ROOT"
  if [[ ! -x "$dir/bin/python" ]]; then
    uv python install "$PYTHON_VERSION" || true
    uv venv --python "$PYTHON_VERSION" "$dir"
  fi
  echo "$dir"
}

pipx() {
  local dir="$1"; shift
  uv pip install --python "$dir/bin/python" "$@"
}

install_torch() {
  local dir="$1"
  pipx "$dir" torch torchaudio --index-url "$TORCH_INDEX"
  pipx "$dir" numpy soundfile librosa scipy
}
