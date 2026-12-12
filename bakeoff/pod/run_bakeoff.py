#!/usr/bin/env python3
"""run_bakeoff.py v2 - ON THE POD (system python3, stdlib only). Runs this pod's tools from manifest.json.
Order is tool-major (all songs through tool A, then tool B), in the pod's list order, in two phases:
  smoke: the 30-second clip s00 through EVERY tool first. A tool that fails here is not run on the real songs.
  real : s01..s04 through every tool that passed the smoke run.
A run counts as ok only if the process exits 0 (batch listeners: per-song) AND tools/validate.py passes for that song.
Exit 10 = skipped (e.g. SAM-Audio without the licence). Per tool, the runner first waits for that tool's venv, weights
and the GPU self-check; anything that failed shows up as 'not-run: <reason>'. It never runs past the in-pod deadline:
every run's timeout is cut to the time left minus the pull reserve.
Outputs: out/<pod>/<song>/<tool>/..., out/<pod>/_logs/<tool>__<song>.log, out/<pod>/results.csv, out/<pod>/results.json,
state/progress.json, state/DONE."""
import argparse, csv, json, os, signal, subprocess, sys, time
from pathlib import Path

BK = Path(os.environ.get("BK", "/workspace/bk")); KIT = BK / "kit"; ST = BK / "state"
STUBS = set(filter(None, os.environ.get("BK_STUB_TOOLS", "").split(",")))   # fake-pod test only


class Runner:
    def __init__(self, pod):
        self.M = json.loads((KIT / "manifest.json").read_text()); self.P = json.loads((KIT / "pods" / "pods.json").read_text())
        self.spec = next(p for p in self.P["pods"] if p["name"] == pod); self.pod = pod
        self.out = BK / "out" / pod; (self.out / "_logs").mkdir(parents=True, exist_ok=True)
        self.songs = json.loads((BK / "inputs" / "prepared.json").read_text())
        self.res = {}; self.rows = []; self.t0 = time.time()
        self.deadline = float(os.environ.get("DEADLINE_EPOCH", "0") or 0)
        self.reserve = 60 * float(self.P["run"].get("pull_reserve_min", 6) + 2)
        self.sam = os.environ.get("SAM_ENABLED") == "1"
        self.lite = str(BK / "venvs" / "lite" / "bin" / "python")
        self.progress("starting")

    # ---------- bookkeeping
    def progress(self, now, **kw):
        done = sum(1 for v in self.res.values() if v["status"] != "running")
        d = {"t": time.strftime("%H:%M:%S"), "now": now, "runs_finished": done, "elapsed_min": round((time.time() - self.t0) / 60, 1),
             "ok": sum(1 for v in self.res.values() if v["status"] == "ok"),
             "not_ok": sorted({f"{k[1]}:{v['status']}" for k, v in self.res.items() if v["status"] not in ("ok", "running")})[:40], **kw}
        tmp = ST / "progress.json.tmp"; tmp.write_text(json.dumps(d)); os.replace(tmp, ST / "progress.json")

    def record(self, phase, tool, song, status, rc=None, secs=0.0, problems=""):
        self.res[(phase, tool, song)] = {"status": status}
        row = {"run_id": os.environ.get("RUN_ID", ""), "pod": self.pod, "phase": phase, "tool": tool, "song": song, "status": status,
               "rc": rc, "seconds": round(secs, 1), "problems": problems[:500], "finished": time.strftime("%Y-%m-%d %H:%M:%S")}
        self.rows.append(row); new = not (self.out / "results.csv").exists()
        with open(self.out / "results.csv", "a", newline="") as f:
            w = csv.DictWriter(f, list(row)); w.writeheader() if new else None; w.writerow(row)
        print(f"{row['finished']} {phase:5s} {tool:15s} {song}: {status} {problems[:160]}", flush=True)

    def status(self, tool, song):
        for ph in ("real", "smoke"):
            if (ph, tool, song) in self.res: return self.res[(ph, tool, song)]["status"]
        return None

    def left_s(self):
        return (self.deadline - time.time() - self.reserve) if self.deadline else 10 ** 9

    # ---------- readiness
    def ready(self, tool):
        t = self.M["tools"][tool]
        if t.get("optional_env") == "SAM_ENABLED" and not self.sam: return "skipped: SAM-Audio licence not enabled (SAM_ENABLED=0)"
        if tool in STUBS: return None
        v = t["venv"]
        while v != "@system":
            if (ST / "venvs" / f"{v}.ok").exists(): break
            if (ST / "venvs" / f"{v}.failed").exists(): return f"not-run: venv {v} failed: {(ST / 'venvs' / f'{v}.failed').read_text()[:200]}"
            if (ST / "venvs" / f"{v}.skipped").exists(): return f"skipped: venv {v} disabled"
            if self.left_s() < 120: return f"not-run: out of time waiting for venv {v}"
            self.progress(f"waiting for venv {v} ({tool})"); time.sleep(5)
        for a in t.get("assets", []):
            while not (ST / "assets" / f"{a}.ok").exists():
                f = ST / "assets" / f"{a}.failed"
                if f.exists(): return f"not-run: weights {a}: {f.read_text()[:300]}"
                if self.left_s() < 120: return f"not-run: out of time waiting for weights {a}"
                self.progress(f"waiting for weights {a} ({tool})"); time.sleep(5)
        for r in t.get("code", []):
            while not (ST / "assets" / f"code_{r}.ok").exists():
                if (ST / "assets" / f"code_{r}.failed").exists(): return f"not-run: code {r} failed to download"
                if self.left_s() < 120: return f"not-run: out of time waiting for code {r}"
                time.sleep(3)
        if t.get("gpu"):
            while not (ST / "GPU_OK").exists():
                if (ST / "GPU_FAILED").exists(): return "not-run: GPU self-check failed"
                if self.left_s() < 120: return "not-run: out of time waiting for GPU check"
                self.progress(f"waiting for GPU self-check ({tool})"); time.sleep(5)
        return None

    def deps(self, tool, song):
        t = self.M["tools"][tool]
        bad = [n for n in t.get("needs", []) if self.status(n, song) != "ok"]
        if bad: return f"not-run: needs {', '.join(bad)} (not ok for {song})"
        if t.get("needs_any") and not any(self.status(n, song) == "ok" for n in t["needs_any"]):
            return f"not-run: needs one of {', '.join(t['needs_any'])}"
        return None

    # ---------- execution
    def cmd(self, tool, song=None, songs_file=None, smoke=0):
        t = self.M["tools"][tool]
        py = sys.executable if t["venv"] == "@system" else str(BK / "venvs" / t["venv"] / "bin" / "python")
        sub = {"{venv}": py, "{tools}": str(KIT / "tools"), "{pod_out}": str(self.out), "{model_root}": str(BK / "models"),
               "{code_root}": str(BK / "code"), "{smoke}": str(smoke), "{songs_file}": str(songs_file or "")}
        if song: sub.update({"{song}": song["wav"], "{song_id}": song["id"], "{out}": str(self.out / song["id"] / tool)})
        c = []
        for x in t["cmd"]:
            for k, v in sub.items(): x = x.replace(k, v)
            c.append(x)
        if tool in STUBS: c = [self.lite, str(KIT / "pod" / "stub_tool.py"), "--tool", tool, "--manifest", str(KIT / "manifest.json")] + c[2:]
        return c

    def execute(self, c, logname, timeout):
        env = dict(os.environ, MODEL_ROOT=str(BK / "models"), CODE_ROOT=str(BK / "code"), HF_HOME=str(BK / "models" / "hf-cache"),
                   TORCH_HOME=str(BK / "models" / "torch"), PYTHONUNBUFFERED="1", BK_LOGDIR=str(ST / "logs"))
        t = time.time()
        with open(self.out / "_logs" / logname, "a") as lf:
            lf.write(f"$ {' '.join(c)}\n"); lf.flush()
            p = subprocess.Popen(c, stdout=lf, stderr=subprocess.STDOUT, env=env, start_new_session=True)
            try: rc = p.wait(timeout=max(30, timeout))
            except subprocess.TimeoutExpired:
                try: os.killpg(p.pid, signal.SIGKILL)
                except Exception: pass
                p.wait(); rc = "timeout"
            lf.write(f"\n[exit {rc} after {time.time() - t:.0f}s]\n")
        return rc, time.time() - t

    def validate(self, tool, song, smoke):
        r = subprocess.run([self.lite, str(KIT / "tools" / "validate.py"), "--manifest", str(KIT / "manifest.json"), "--tool", tool,
                            "--out", str(self.out / song["id"] / tool), "--song", song["wav"], "--smoke", str(smoke)], capture_output=True, text=True, timeout=600)
        try: d = json.loads(r.stdout.strip().splitlines()[-1])
        except Exception: d = {"status": "invalid", "problems": [f"validator crashed: {r.stderr[-300:]}"]}
        return d.get("status"), "; ".join(d.get("problems") or []) or d.get("why") or ""

    def run_tool(self, tool, songs, phase):
        t = self.M["tools"][tool]; smoke = 1 if phase == "smoke" else 0
        why = self.ready(tool)
        if why:
            for s in songs: self.record(phase, tool, s["id"], why.split(":")[0], problems=why)
            return
        todo = []
        for s in songs:
            d = self.deps(tool, s["id"])
            if d: self.record(phase, tool, s["id"], "not-run", problems=d)
            else: todo.append(s)
        if not todo: return
        if t["kind"] == "batch":
            left = self.left_s()
            if left < 180:
                for s in todo: self.record(phase, tool, s["id"], "not-run", problems="out of time before the deadline")
                return
            sf = self.out / "_logs" / f"{tool}__{phase}_songs.json"
            sf.write_text(json.dumps([{"id": s["id"], "wav": s["wav"], "listen_wav": s["listen_wav"], "seconds": s["seconds"],
                                       "out": str(self.out / s["id"] / tool)} for s in todo]))
            for s in todo: self.res[(phase, tool, s["id"])] = {"status": "running"}
            self.progress(f"{phase}: {tool} on {len(todo)} song(s)")
            rc, secs = self.execute(self.cmd(tool, songs_file=sf, smoke=smoke), f"{tool}__{phase}.log", min(t["timeout_s"], left))
            for s in todo:
                if rc == 10: self.record(phase, tool, s["id"], "skipped", rc, secs); continue
                st, pr = self.validate(tool, s, smoke)
                status = "ok" if st == "ok" else ("timeout" if rc == "timeout" else "failed")
                self.record(phase, tool, s["id"], status, rc, secs / len(todo), pr if status != "ok" else "")
            return
        for s in todo:
            left = self.left_s()
            if left < 120: self.record(phase, tool, s["id"], "not-run", problems="out of time before the deadline"); continue
            self.res[(phase, tool, s["id"])] = {"status": "running"}; self.progress(f"{phase}: {tool} on {s['id']}")
            rc, secs = self.execute(self.cmd(tool, song=s, smoke=smoke), f"{tool}__{s['id']}.log", min(t["timeout_s"], left))
            if rc == 10: self.record(phase, tool, s["id"], "skipped", rc, secs, "tool reported skip (exit 10)"); continue
            st, pr = self.validate(tool, s, smoke)
            if rc == 0 and st == "ok": self.record(phase, tool, s["id"], "ok", rc, secs)
            else:
                status = "timeout" if rc == "timeout" else "failed"
                self.record(phase, tool, s["id"], status, rc, secs, (f"exit {rc}; " if rc != 0 else "") + (pr or "") + f" (log: _logs/{tool}__{s['id']}.log)")

    def main(self):
        tools = self.spec["tools"]
        smoke = [s for s in self.songs if s["id"] == "s00"]; real = [s for s in self.songs if s["id"] != "s00"]
        for tool in tools: self.run_tool(tool, smoke, "smoke")
        passed = [t for t in tools if self.status(t, "s00") == "ok"]
        for tool in tools:
            if tool not in passed:
                st = self.status(tool, "s00") or "not-run"
                for s in real: self.record("real", tool, s["id"], "not-run" if st != "skipped" else "skipped", problems=f"smoke clip result was '{st}'")
                continue
            self.run_tool(tool, real, "real")
        summary = {"pod": self.pod, "finished": time.strftime("%Y-%m-%d %H:%M:%S"), "minutes": round((time.time() - self.t0) / 60, 1),
                   "ok": sum(1 for r in self.rows if r["status"] == "ok"), "runs": len(self.rows), "rows": self.rows}
        (self.out / "results.json").write_text(json.dumps(summary, indent=2))
        self.progress("done"); (ST / "DONE").write_text(f"{summary['ok']}/{summary['runs']} ok in {summary['minutes']} min")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--pod", required=True); a = ap.parse_args()
    Runner(a.pod).main()
