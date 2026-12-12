#!/usr/bin/env bash
# Create every bake-off venv with uv, in parallel groups.
# Safe to re-run. Does not launch a pod or download model weights.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/_common.sh"
need_uv
mkdir -p "$VENV_ROOT"
JOBS="${INSTALL_JOBS:-4}"

# Group A: independent installs that only need PyPI
GROUP_A=(
  install_split.sh
  install_measure.sh
  install_measure_essentia.sh
  install_listen_nvidia.sh
  install_listen_kimi.sh
  install_listen_minicpm.sh
  install_listen_gemma.sh
  install_listen_voxtral.sh
  install_mix_stemfx.sh
)

# Group B: installs that also use cloned code under $CODE_ROOT
GROUP_B=(
  install_split_scnet.sh
  install_split_sam.sh
  install_split_audiosep.sh
  install_split_banquet.sh
  install_measure_allin1.sh
  install_measure_songformer.sh
  install_listen_moss.sh
  install_listen_step_r1.sh
  install_listen_step2.sh
  install_listen_mimo.sh
  install_mix_fxnorm.sh
  install_mix_dasp.sh
  install_mix_diffmst.sh
  install_mix_megami.sh
  install_mix_llm2fx.sh
  install_mix_text2fx.sh
)

run_group() {
  local -n arr=$1
  local pids=()
  local running=0
  local fail=0
  for script in "${arr[@]}"; do
    echo "=== start $script ==="
    bash "$HERE/$script" >"$VENV_ROOT/${script%.sh}.log" 2>&1 &
    pids+=($!)
    running=$((running + 1))
    if (( running >= JOBS )); then
      if ! wait "${pids[0]}"; then
        echo "FAIL ${arr[0]} (see log)"
        fail=1
      fi
      pids=("${pids[@]:1}")
      arr=("${arr[@]:1}")
      running=$((running - 1))
    fi
  done
  for pid in "${pids[@]+"${pids[@]}"}"; do
    if ! wait "$pid"; then
      echo "FAIL a script in this group (see $VENV_ROOT/*.log)"
      fail=1
    fi
  done
  return $fail
}

# Simpler, more reliable parallel runner
run_list() {
  local fail=0
  local pids=()
  local names=()
  for script in "$@"; do
    while (( ${#pids[@]} >= JOBS )); do
      if ! wait "${pids[0]}"; then
        echo "FAIL ${names[0]} — see $VENV_ROOT/${names[0]%.sh}.log"
        fail=1
      else
        echo "OK ${names[0]}"
      fi
      pids=("${pids[@]:1}")
      names=("${names[@]:1}")
    done
    echo "=== start $script ==="
    bash "$HERE/$script" >"$VENV_ROOT/${script%.sh}.log" 2>&1 &
    pids+=($!)
    names+=("$script")
  done
  for i in "${!pids[@]}"; do
    if ! wait "${pids[$i]}"; then
      echo "FAIL ${names[$i]} — see $VENV_ROOT/${names[$i]%.sh}.log"
      fail=1
    else
      echo "OK ${names[$i]}"
    fi
  done
  return $fail
}

FAIL=0
run_list "${GROUP_A[@]}" || FAIL=1
run_list "${GROUP_B[@]}" || FAIL=1
echo "Install finished. Logs in $VENV_ROOT/*.log"
exit $FAIL
