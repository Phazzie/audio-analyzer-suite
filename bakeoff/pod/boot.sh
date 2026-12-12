#!/usr/bin/env bash
# boot.sh - first thing the pod runs (from the create call's start command, detached with setsid/nohup).
# 1) make folders  2) make sure python3 exists  3) pod server (so the box sees the pod within a minute)
# 4) watchdog (deadline / FAILED / DONE-without-ACK / ACK self-terminate)  5) lanes.py (installs, downloads, run).
set -u
BK=${BK:-/workspace/bk}; export BK
mkdir -p "$BK/state/logs" "$BK/inputs" "$BK/out"
log() { echo "$(date +%H:%M:%S) $*" >> "$BK/state/boot.log"; }
log "boot: pod ${POD_NAME:-?} id ${RUNPOD_POD_ID:-?} run ${RUN_ID:-?}; deadline epoch ${DEADLINE_EPOCH:-none}"
if ! command -v python3 >/dev/null 2>&1; then
  log "no python3 in image: apt-get install python3"
  (export DEBIAN_FRONTEND=noninteractive; apt-get update -q && apt-get install -y -q --no-install-recommends python3 ca-certificates) >> "$BK/state/logs/apt_python.log" 2>&1
fi
command -v python3 >/dev/null 2>&1 || { log "FAILED: no python3"; echo "no python3 on the pod" > "$BK/state/FAILED"; }
nohup python3 "$BK/kit/pod/pod_server.py" --root "$BK" --port "${WORKER_PORT:-8188}" >> "$BK/state/logs/pod_server.log" 2>&1 &
log "pod server started (pid $!)"
nohup python3 "$BK/kit/pod/watchdog.py" >> "$BK/state/logs/watchdog_stdout.log" 2>&1 &
log "watchdog started (pid $!)"
[ -f "$BK/state/FAILED" ] && exit 1
exec python3 "$BK/kit/pod/lanes.py" >> "$BK/state/logs/lanes_stdout.log" 2>&1
