#!/usr/bin/env python3
"""lanes.py - ON THE POD (system python3, stdlib). Started by boot.sh after the pod server and watchdog are up.
Lanes (all logged to state/boot.log, per-step logs in state/logs/):
  1. apt (ffmpeg, libsndfile1, sox, git)      -> state/APT_OK
  2. uv 0.13.8 (official pinned installer, pip fallback)
  3. lite venv (needed by downloads, input prep and the output checks)
  4. downloads: pod/fetch_assets.py in the background (git repos first, then weights in tool order)
  5. GPU self-check as soon as a torch venv exists (R1.1 pod: system torch + a real vLLM serve of opt-125m)
  6. venv installs, up to 3 at once, each waits for its git repo; per-venv markers state/venvs/<v>.ok|.failed;
     the current step of every lane goes to state/lanes.json (the box stops the pod if a step hangs > 15 min)
  7. waits for the box's uploads (state/INPUTS_COMPLETE), runs pod/prep_inputs.py -> state/INPUTS_READY
  8. runs pod/run_bakeoff.py (it waits per tool for that tool's venv/weights/GPU check) -> state/DONE
Any lane error that makes the run pointless (lite venv, GPU check, input prep, runner crash) -> state/FAILED."""
import json, os, shutil, subprocess, sys, threading, time
from pathlib import Path

BK = Path(os.environ.get("BK", "/workspace/bk")); KIT = BK / "kit"; ST = BK / "state"; LOGS = ST / "logs"
FAKE = os.environ.get("BK_FAKE_POD") == "1"
POD = os.environ["POD_NAME"]
M = json.loads((KIT / "manifest.json").read_text()); P = json.loads((KIT / "pods" / "pods.json").read_text())
SPEC = next(p for p in P["pods"] if p["name"] == POD)
SAM = os.environ.get("SAM_ENABLED") == "1"
lanes = {}; lk = threading.Lock()


def log(m):
    line = time.strftime("%H:%M:%S ") + m
    with lk, open(ST / "boot.log", "a") as f: f.write(line + "\n")
    print(line, flush=True)


def lane(name, step):
    with lk:
        lanes[name] = {"step": step, "since": time.strftime("%H:%M:%S"), "since_epoch": int(time.time())}
        (ST / "lanes.json").write_text(json.dumps(lanes))


def fail(why):
    log(f"FAILED: {why}"); (ST / "FAILED").write_text(why[:1500])


def run(cmd, logname, timeout, env=None, shell=False):
    with open(LOGS / logname, "a") as lf:
        try:
            return subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT, timeout=timeout, env=env, shell=shell).returncode
        except subprocess.TimeoutExpired:
            lf.write(f"\nTIMEOUT after {timeout}s\n"); return 124


def env_base():
    e = dict(os.environ)
    e.update(VENV_ROOT=str(BK / "venvs"), CODE_ROOT=str(BK / "code"), MODEL_ROOT=str(BK / "models"), HF_HOME=str(BK / "models" / "hf-cache"),
             TORCH_HOME=str(BK / "models" / "torch"), UV_CACHE_DIR=str(BK / "uv-cache"), UV_PYTHON_INSTALL_DIR=str(BK / "uv-python"),
             HF_XET_HIGH_PERFORMANCE="1", PYTHONUNBUFFERED="1", BK=str(BK))
    e["PATH"] = str(Path.home() / ".local" / "bin") + ":" + e.get("PATH", "")
    if FAKE: e.update(CPU_ONLY="1", TORCH_INDEX="https://download.pytorch.org/whl/cpu")
    return e


def apt():
    if FAKE: (ST / "APT_OK").write_text("fake"); return True
    lane("apt", "apt-get install ffmpeg libsndfile1 sox git")
    rc = run("export DEBIAN_FRONTEND=noninteractive; apt-get update -q && apt-get install -y -q --no-install-recommends ffmpeg libsndfile1 sox git curl ca-certificates",
             "apt.log", 900, shell=True)
    if rc: log(f"apt rc={rc} (continuing; tools that need ffmpeg will say so)")
    (ST / "APT_OK").write_text(f"rc={rc}"); lane("apt", "done"); return rc == 0


def uv(env):
    if shutil.which("uv", path=env["PATH"]): return True
    lane("uv", "install uv 0.13.8")
    rc = run("curl -LsSf https://astral.sh/uv/0.13.8/install.sh | env UV_NO_MODIFY_PATH=1 sh", "uv.log", 300, env=env, shell=True)
    if rc or not shutil.which("uv", path=env["PATH"]):
        rc = run([sys.executable, "-m", "pip", "install", "--user", "--break-system-packages", "uv==0.13.8"], "uv.log", 300, env=env)
    ok = bool(shutil.which("uv", path=env["PATH"])); lane("uv", "done" if ok else "FAILED"); return ok


def install(v, env):
    d = ST / "venvs"; d.mkdir(exist_ok=True)
    spec = M["venvs"][v]
    for r in spec.get("code", []):
        lane(f"venv:{v}", f"waiting for git repo {r}")
        while not (ST / "assets" / f"code_{r}.ok").exists():
            if (ST / "assets" / f"code_{r}.failed").exists():
                (d / f"{v}.failed").write_text(f"code repo {r} failed to download"); log(f"venv {v}: repo {r} failed"); return False
            time.sleep(3)
    lane(f"venv:{v}", f"installing ({spec['script']})"); t = time.time()
    rc = run(["bash", str(KIT / spec["script"])], f"install_{v}.log", spec["timeout_s"], env=env)
    if rc == 0: (d / f"{v}.ok").write_text(f"{time.time() - t:.0f}s"); log(f"venv {v} ok ({time.time() - t:.0f}s)")
    elif rc == 10: (d / f"{v}.skipped").write_text("disabled"); log(f"venv {v} skipped (disabled)")
    else:
        tailtxt = (LOGS / f"install_{v}.log").read_text(errors="replace")[-600:]
        (d / f"{v}.failed").write_text(f"rc={rc}\n{tailtxt}"); log(f"venv {v} FAILED rc={rc}")
    lane(f"venv:{v}", "done"); return rc == 0


def gpu_check(env):
    lane("gpu", "waiting for a torch venv")
    if SPEC.get("gpu_check") == "vllm":
        lane("gpu", "vllm opt-125m serve test")
        rc = run([sys.executable, str(KIT / "pod" / "gpu_check.py"), "--vllm"], "gpu_check.log", 1500, env=env)
    else:
        cands = [v for v in ("split", "demucs", "nvidia", "moss", "step2", "megami") if v in SPEC["venvs"]]
        while True:
            ok = [v for v in cands if (ST / "venvs" / f"{v}.ok").exists()]
            if ok: break
            if all((ST / "venvs" / f"{v}.failed").exists() for v in cands): fail("GPU check impossible: every torch venv failed"); return
            time.sleep(5)
        lane("gpu", f"torch check with {ok[0]}")
        rc = run([sys.executable, str(KIT / "pod" / "gpu_check.py"), "--python", str(BK / "venvs" / ok[0] / "bin" / "python")], "gpu_check.log", 600, env=env)
    lane("gpu", "done")
    if rc: fail("GPU self-check failed: " + ((ST / "GPU_FAILED").read_text()[:800] if (ST / "GPU_FAILED").exists() else f"rc={rc}"))


def main():
    for d in (LOGS, ST / "assets", ST / "venvs", BK / "code", BK / "models", BK / "out" / POD): d.mkdir(parents=True, exist_ok=True)
    src = os.environ.get("BK_FAKE_VENV_SRC")
    if FAKE and src and not (BK / "venvs").exists():
        (BK / "venvs").mkdir()
        for v in os.listdir(src): os.symlink(os.path.join(src, v), BK / "venvs" / v)   # fake-pod test only: reuse the box's CPU venvs
    (BK / "venvs").mkdir(exist_ok=True)
    log(f"lanes start: pod {POD}, fake={FAKE}, SAM={SAM}")
    env = env_base()
    apt_t = threading.Thread(target=apt); apt_t.start()
    if not uv(env): fail("uv install failed"); return
    lane("lite", "installing lite venv")
    if FAKE and (BK / "venvs" / "lite" / "bin" / "python").exists() and os.environ.get("BK_FAKE_REUSE_VENVS") == "1":
        (ST / "venvs" / "lite.ok").write_text("reused (fake)")
    elif not install("lite", env): fail("lite venv failed (see logs/install_lite.log)"); return
    lite = str(BK / "venvs" / "lite" / "bin" / "python")
    fa = subprocess.Popen([lite, str(KIT / "pod" / "fetch_assets.py"), "--manifest", str(KIT / "manifest.json"), "--pods", str(KIT / "pods" / "pods.json"), "--pod", POD],
                          stdout=open(LOGS / "fetch_stdout.log", "a"), stderr=subprocess.STDOUT, env=env)
    threading.Thread(target=lambda: (lane("downloads", "running"), fa.wait(), lane("downloads", f"exited rc={fa.returncode}")), daemon=True).start()
    if not FAKE: threading.Thread(target=gpu_check, args=(env,), daemon=True).start()
    else: (ST / "GPU_OK").write_text("fake pod: no GPU check")
    apt_t.join()
    stubs = set(filter(None, os.environ.get("BK_STUB_TOOLS", "").split(",")))
    used = {M["tools"][t]["venv"] for t in SPEC["tools"] if t not in stubs}
    todo = [v for v in SPEC["venvs"] if v != "lite" and v in used and not (v == "sam" and not SAM)]
    skipped = [v for v in SPEC["venvs"] if v != "lite" and v not in used]
    if skipped: log(f"venvs not needed by any (non-stub) tool here: {skipped}")
    if FAKE and os.environ.get("BK_FAKE_REUSE_VENVS") == "1":
        for v in todo:
            if (BK / "venvs" / v / "bin" / "python").exists(): (ST / "venvs" / f"{v}.ok").write_text("reused (fake)")
        todo = [v for v in todo if not (ST / "venvs" / f"{v}.ok").exists()]
    sem = threading.Semaphore(3)
    def inst(v):
        with sem: install(v, env)
    ths = [threading.Thread(target=inst, args=(v,), daemon=True) for v in todo]
    for t in ths: t.start()
    lane("inputs", "waiting for the box's uploads")
    while not (ST / "INPUTS_COMPLETE").exists():
        if (ST / "FAILED").exists(): return
        time.sleep(2)
    lane("inputs", "prep_inputs")
    rc = run([lite, str(KIT / "pod" / "prep_inputs.py")], "prep_inputs.log", 900, env=env)
    if rc or not (ST / "INPUTS_READY").exists(): fail(f"input prep failed rc={rc} (see logs/prep_inputs.log)"); return
    lane("inputs", "ready")
    lane("runner", "running")
    rc = run([sys.executable, str(KIT / "pod" / "run_bakeoff.py"), "--pod", POD], "runner.log", None, env=env)
    lane("runner", f"exited rc={rc}")
    if rc and not (ST / "DONE").exists(): fail(f"runner crashed rc={rc} (see logs/runner.log)")


if __name__ == "__main__":
    try: main()
    except Exception as e:
        import traceback; fail(f"lanes crashed: {e!r}"); traceback.print_exc()
