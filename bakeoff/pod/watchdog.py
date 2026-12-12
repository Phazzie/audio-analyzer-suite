#!/usr/bin/env python3
"""watchdog.py - ON THE POD (system python3, stdlib). The box is the primary terminator; this is the backup.
The pod terminates ITSELF when:
  - DEADLINE_EPOCH passes (the box sets it to its own deadline + 3 min), or
  - state/FAILED has existed FAILED_GRACE_MIN (default 10) minutes (time for the box to pull logs), or
  - state/DONE has existed DONE_GRACE_MIN (default 30) minutes with no state/ACK (box lost), or
  - state/ACK exists (box pulled and verified everything) -> 30 s later.
Uses RunPod's pod-scoped RUNPOD_API_KEY + RUNPOD_POD_ID (v2 REST terminate), falls back to `runpodctl remove pod`."""
import json, os, shutil, subprocess, time, urllib.request

BK = os.environ.get("BK", "/workspace/bk"); ST = os.path.join(BK, "state")
LOG = os.path.join(ST, "watchdog.log")


def log(m):
    with open(LOG, "a") as f: f.write(time.strftime("%H:%M:%S ") + m + "\n")


def age_min(name):
    p = os.path.join(ST, name)
    return (time.time() - os.path.getmtime(p)) / 60 if os.path.exists(p) else None


def terminate(why):
    log(f"SELF-TERMINATE: {why}")
    pod, key = os.environ.get("RUNPOD_POD_ID", ""), os.environ.get("RUNPOD_API_KEY", "")
    if os.environ.get("BK_FAKE_POD") == "1":
        open(os.path.join(ST, "SELF_TERMINATED"), "w").write(why); log("(fake pod: would terminate here)"); return True
    for attempt in range(3):
        if pod and key:
            try:
                r = urllib.request.Request(f"https://api.runpod.io/v2/pods/{pod}/action", data=json.dumps({"action": "terminate"}).encode(),
                                           method="POST", headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                                                   "User-Agent": "bakeoff-pod-watchdog/2"})
                urllib.request.urlopen(r, timeout=30); log("terminate requested via REST"); return True
            except Exception as e: log(f"REST terminate failed: {e}")
        if shutil.which("runpodctl"):
            rc = subprocess.call(["runpodctl", "remove", "pod", pod]); log(f"runpodctl remove pod -> {rc}")
            if rc == 0: return True
        time.sleep(20)
    return False


def main():
    dl = float(os.environ.get("DEADLINE_EPOCH", "0") or 0)
    fg = float(os.environ.get("FAILED_GRACE_MIN", "10")); dg = float(os.environ.get("DONE_GRACE_MIN", "30"))
    log(f"watchdog up; deadline {time.strftime('%H:%M:%S', time.localtime(dl)) if dl else 'NONE'}; failed grace {fg} min; done grace {dg} min")
    while True:
        why = None
        if dl and time.time() >= dl: why = "deadline reached"
        elif (a := age_min("FAILED")) is not None and a >= fg: why = f"FAILED for {a:.0f} min"
        elif age_min("ACK") is not None: time.sleep(30); why = "box acknowledged all results"
        elif (a := age_min("DONE")) is not None and a >= dg: why = f"DONE for {a:.0f} min with no ACK from the box"
        if why:
            if terminate(why): return
        time.sleep(15)


if __name__ == "__main__":
    main()
