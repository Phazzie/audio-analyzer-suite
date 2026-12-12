#!/usr/bin/env python3
"""launch_pods.py - ON THE BOX. Plans, checks, fake-runs and (only with Taurean's explicit go) runs the 5-pod bake-off.

  python3 pods/launch_pods.py plan       [--sam]                 layout, cards, time and money (no network)
  python3 pods/launch_pods.py preflight  [--sam] --songs DIR     READ-ONLY live checks: balance, prices/stock, HF access,
                                                                 URL weights reachable, proxy lets our client through,
                                                                 no leftover pods, kit size; prints GO / NO-GO
  python3 pods/launch_pods.py fake       --songs DIR [--stub ...] the whole run against a local fake RunPod API whose
                                                                 'pods' are local processes running the real kit
  python3 pods/launch_pods.py go         --songs DIR --approved-by-taurean "<his words>"   (+ env BAKEOFF_GO=1)

Money rules (pods/pods.json "run"): spend counted per own pod as elapsed x rate; before each create the launcher adds
that pod's worst case (its deadline at its actual rate) to the others' and refuses if it would pass the cap
($6.50) or leave the balance under the floor ($2.00). A background timer terminates everything at the cap.
Every pod also gets DEADLINE_EPOCH = its deadline + 3 min and terminates itself (pod/watchdog.py).
Stops a pod when: no answer for 10 min after create, no progress for 10 min, a setup step stuck past its limit,
FAILED, its deadline, or the cap. Terminate is always followed by a check that the pod is gone.
Results are copied back with sha256 checks to runs/<run id>/<pod>/ before the pod is told it may go (POST /ack).
"""
import argparse, base64, hashlib, io, json, os, secrets, signal, subprocess, sys, tarfile, threading, time, urllib.error, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
P = json.loads((HERE / "pods.json").read_text()); M = json.loads((ROOT / "manifest.json").read_text()); R = P["run"]
API = os.environ.get("BAKEOFF_API", "https://api.runpod.io/v2"); GQL = os.environ.get("BAKEOFF_GQL", "https://api.runpod.io/graphql")
UA = R["user_agent"]; PORT = R["port"]
KIT_FILES = ["manifest.json", "pods/pods.json"] + [f"pod/{n}" for n in ("boot.sh", "pod_server.py", "watchdog.py", "lanes.py", "fetch_assets.py",
            "prep_inputs.py", "gpu_check.py", "run_bakeoff.py", "stub_tool.py")] + \
            sorted(str(p.relative_to(ROOT)) for d in ("tools", "install", "prompts") for p in (ROOT / d).iterdir() if p.is_file() and p.suffix in (".py", ".sh", ".txt", ".json", ".jinja"))
LOCK = threading.Lock()


# ------------------------------------------------------------------ small helpers
def now(): return time.strftime("%Y-%m-%d %H:%M:%S")


class Log:
    def __init__(self, path): self.path = path; path.parent.mkdir(parents=True, exist_ok=True)
    def __call__(self, m):
        line = f"{now()} ET  {m}"
        with LOCK:
            print(line, flush=True)
            with open(self.path, "a") as f: f.write(line + "\n")


def http(method, url, body=None, headers=None, timeout=60, raw=False):
    h = {"User-Agent": UA, **(headers or {})}
    data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
    if data is not None and not isinstance(body, bytes): h.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, method=method, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read(); return r.status, (b if raw else (json.loads(b) if b else {}))
    except urllib.error.HTTPError as e:
        b = e.read()
        try: return e.code, json.loads(b)
        except Exception: return e.code, {"detail": b[:300].decode(errors="replace")}
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        return 0, {"error": f"network: {e!r}"}


def rp(method, path, body=None):
    key = os.environ.get("RUNPOD_API_KEY") or sys.exit("RUNPOD_API_KEY not set")
    return http(method, API + path, body, {"Authorization": f"Bearer {key}"})


def balance():
    key = os.environ.get("RUNPOD_API_KEY") or sys.exit("RUNPOD_API_KEY not set")
    s, r = http("POST", GQL, {"query": "query { myself { clientBalance currentSpendPerHr } }"}, {"Authorization": f"Bearer {key}"})
    if s != 200 or "data" not in r: raise RuntimeError(f"balance query failed: {s} {str(r)[:200]}")
    return float(r["data"]["myself"]["clientBalance"]), float(r["data"]["myself"]["currentSpendPerHr"] or 0)


def catalog():
    s, r = rp("GET", "/catalog/gpus?include=AVAILABILITY&product=POD")
    if s != 200: raise RuntimeError(f"catalog query failed: {s}")
    g = r["gpus"] if isinstance(r, dict) else r
    return {x["id"]: x for x in g}


def card_price(cat, card):
    g = cat.get(card["gpu"]); cl = card["cloud"].lower()
    if not g: return None, "not in catalog"
    if cl == "community" and not g.get("community"): return None, "no community offer"
    if (g.get("maxCount") or {}).get(cl, 1) == 0: return None, f"maxCount 0 on {cl}"
    return float(g["price"][cl]), str(g.get("availability"))


def kit_b64():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for f in KIT_FILES: tf.add(ROOT / f, arcname=f)
    return base64.b64encode(buf.getvalue()).decode()


def pods_for(a):
    out = []
    for p in P["pods"]:
        p = dict(p)
        if p["name"] == "split" and a.sam: p["volume_gb"] = p.get("volume_gb_with_sam", p["volume_gb"])
        p["cards"] = [c for c in p["cards"] if not c.get("needs_flag") or getattr(a, c["needs_flag"].lstrip("-").replace("-", "_"), False)]
        out.append(p)
    return [p for p in out if not a.pods or p["name"] in a.pods.split(",")]


def money(pods, prices=None):
    """expected and worst-case $ per pod. prices: {pod: (first affordable card rate, last card ceiling)}"""
    rows = []
    for p in pods:
        lo = prices[p["name"]][0] if prices and prices.get(p["name"]) else p["cards"][0]["ceiling"]
        hi = max(c["ceiling"] for c in p["cards"])
        rows.append({"pod": p["name"], "expected_min": p["expected_min"], "deadline_min": p["deadline_min"], "rate_expected": lo, "rate_worst": hi,
                     "expected_usd": round(lo * p["expected_min"] / 60, 2), "worst_usd": round(hi * (p["deadline_min"] + R["self_terminate_extra_min"]) / 60, 2)})
    return rows


# ------------------------------------------------------------------ plan / preflight
def cmd_plan(a):
    pods = pods_for(a); kb = len(kit_b64())
    print(f"kit: {len(KIT_FILES)} files, KIT_B64 {kb / 1024:.1f} KiB (limit 128 KiB) -> {'OK' if kb < 128 * 1024 else 'TOO BIG'}")
    tot_e = tot_w = 0
    for p, m in zip(pods, money(pods)):
        assets = set(i for t in p["tools"] for i in M["tools"][t].get("assets", []) if a.sam or M["tools"][t].get("optional_env") != "SAM_ENABLED")
        gb = sum(x.get("size_gb") or 0 for x in M["assets"] if x["id"] in assets)
        print(f"\n[{p['name']}] image {p['image']}  disk {p['container_disk_gb']} GB + volume {p['volume_gb']} GB  weights ~{gb:.0f} GB")
        print("   cards: " + "  ->  ".join(f"{c['gpu'].replace('NVIDIA ', '')} {c['cloud'].lower()} <= ${c['ceiling']}/h" for c in p["cards"]))
        print(f"   tools: {', '.join(p['tools'])}")
        print(f"   time: expected {m['expected_min']} min, deadline {m['deadline_min']} min (+{R['self_terminate_extra_min']} self-terminate)")
        print(f"   money: expected ${m['expected_usd']:.2f} at ${m['rate_expected']}/h; worst ${m['worst_usd']:.2f} (deadline at the highest ceiling)")
        tot_e += m["expected_usd"]; tot_w += m["worst_usd"]
    print(f"\nTOTAL expected ${tot_e:.2f}; worst case ${tot_w:.2f}; cap ${R['spend_cap_usd']:.2f}; balance floor ${R['balance_floor_usd']:.2f}")
    if tot_w > R["spend_cap_usd"]: print("   note: worst case is above the cap, so the cap timer (not the deadlines) is the real limit")


def cmd_preflight(a):
    probs, notes = [], []
    pods = pods_for(a)
    kb = len(kit_b64()); (notes if kb < 128 * 1024 else probs).append(f"KIT_B64 {kb / 1024:.1f} KiB (limit 128 KiB)")
    try:
        bal, sph = balance(); notes.append(f"balance ${bal:.2f}, current spend ${sph:.2f}/h")
        if sph > 0: probs.append(f"something is already billing ${sph:.2f}/h on this account")
    except Exception as e: probs.append(str(e)); bal = None
    s, r = rp("GET", "/pods")
    lst = r if isinstance(r, list) else r.get("pods", []) if isinstance(r, dict) else []
    if s == 200: notes.append(f"pods on the account now: {len(lst)}"); [probs.append(f"pod {x.get('name')} ({x.get('id')}) exists") for x in lst if str(x.get("name", "")).startswith("bakeoff-")]
    else: probs.append(f"pod list failed: {s}")
    cat = catalog(); prices = {}
    for p in pods:
        ok = []
        for c in p["cards"]:
            pr, av = card_price(cat, c)
            tag = f"{c['gpu'].replace('NVIDIA ', '')} {c['cloud'].lower()}: " + (f"${pr}/h ({av})" if pr is not None else av)
            if pr is not None and pr <= c["ceiling"] and av not in ("NONE", "None"): ok.append((pr, tag))
            notes.append(f"  [{p['name']}] {tag}{'' if pr is not None and pr <= c['ceiling'] else '  (skipped: over ceiling / not offered)'}")
        if not ok: probs.append(f"[{p['name']}] no card in stock under its ceiling right now")
        prices[p["name"]] = (ok[0][0] if ok else None, None)
    worst = sum(m["worst_usd"] for m in money(pods)); cap = R["spend_cap_usd"]
    if bal is not None and bal - min(worst, cap) < R["balance_floor_usd"]:
        probs.append(f"balance ${bal:.2f} - worst case ${min(worst, cap):.2f} would go under the ${R['balance_floor_usd']:.2f} floor")
    # HF access + URL weights (read-only HEAD / 1-byte range)
    need = set(i for p in pods for t in p["tools"] for i in M["tools"][t].get("assets", [])
               if a.sam or M["tools"][t].get("optional_env") != "SAM_ENABLED") | {"opt-125m"}
    tok = os.environ.get("HF_TOKEN")
    for x in M["assets"]:
        if x["id"] not in need: continue
        if x["kind"] == "url":
            s2, _ = http("GET", x["url"], headers={"Range": "bytes=0-0"}, timeout=60, raw=True)
            if s2 not in (200, 206): probs.append(f"weights URL {x['id']} -> HTTP {s2}: {x['url']}")
        else:
            s2, info = http("GET", f"https://huggingface.co/api/models/{x['repo_id']}", headers={"Authorization": f"Bearer {tok}"} if tok else {})
            if s2 != 200: probs.append(f"HF {x['repo_id']} -> {s2}"); continue
            sib = [y["rfilename"] for y in info.get("siblings", []) if y["rfilename"].endswith((".json", ".safetensors", ".pt", ".pth", ".bin", ".ckpt"))]
            if info.get("gated") and sib:
                s3, _ = http("GET", f"https://huggingface.co/{x['repo_id']}/resolve/main/{sib[0]}", headers={"Range": "bytes=0-0", **({"Authorization": f"Bearer {tok}"} if tok else {})}, raw=True)
                if s3 not in (200, 206, 302): probs.append(f"HF {x['repo_id']} is gated ({info.get('gated')}) and this token gets {s3}: accept at https://huggingface.co/{x['repo_id']}")
                else: notes.append(f"HF {x['repo_id']} gated, token has access")
    # proxy preflight: a pod id that cannot exist, with the real client and User-Agent
    s4, r4 = http("GET", f"https://zz{secrets.token_hex(6)}-{PORT}.proxy.runpod.net/status", headers={"X-Token": "preflight"}, timeout=30, raw=True)
    blocked = s4 == 403 and b"1010" in (r4 if isinstance(r4, bytes) else json.dumps(r4).encode())
    (probs if blocked else notes).append(f"proxy preflight: HTTP {s4} ({'BLOCKED by Cloudflare for this client' if blocked else 'not blocked'})")
    if a.songs:
        sj = Path(a.songs) / "songs.json"
        if not sj.exists(): probs.append(f"{sj} missing: run scripts/prep_songs.py first")
        else: notes.append(f"songs: {[s['id'] for s in json.loads(sj.read_text())]}")
    else: probs.append("--songs not given")
    print("\n".join(notes)); print()
    print("NO-GO:\n  " + "\n  ".join(probs) if probs else "GO: every read-only check passed (still needs Taurean's explicit go)")
    return 1 if probs else 0


# ------------------------------------------------------------------ one pod's life
class PodRun:
    def __init__(self, spec, ctx):
        self.s, self.c = spec, ctx; self.name = spec["name"]; self.id = None; self.rate = None; self.t0 = None; self.dead = False
        self.token = secrets.token_hex(16); self.state = "pending"; self.why = ""; self.out = ctx.run_dir / self.name
        self.last_sig = None; self.last_change = None; self.first_contact = None; self.uploaded = False; self.pulled = False

    def log(self, m): self.c.log(f"[{self.name}] {m}")

    def spent(self): return 0.0 if not self.t0 else (time.time() - self.t0) / 3600 * self.rate

    def worst(self, rate): return rate * (self.s["deadline_min"] + R["self_terminate_extra_min"]) / 60

    def body(self, card, deadline):
        start = ('BK=${BK:-/workspace/bk}; mkdir -p $BK/kit $BK/state && echo "$KIT_B64" | base64 -d | tar xz -C $BK/kit && '
                 '(nohup setsid bash $BK/kit/pod/boot.sh > $BK/state/boot_stdout.log 2>&1 &) ; '
                 'if [ -x /start.sh ]; then exec /start.sh; else exec sleep infinity; fi')
        env = {"KIT_B64": self.c.kit, "WORKER_TOKEN": self.token, "WORKER_PORT": str(PORT), "POD_NAME": self.name, "RUN_ID": self.c.run_id,
               "DEADLINE_EPOCH": str(int(deadline + 60 * R["self_terminate_extra_min"])), "HF_TOKEN": os.environ.get("HF_TOKEN", ""),
               "SAM_ENABLED": "1" if self.c.a.sam else "0", "FAILED_GRACE_MIN": str(R["failed_grace_min"]), "DONE_GRACE_MIN": str(R["done_grace_min"])}
        env.update(self.c.extra_env)
        return {"name": f"bakeoff-{self.c.run_id}-{self.name}", "cloud": card["cloud"], "image": self.s["image"],
                "gpu": {"id": card["gpu"], "count": 1, "minCudaVersion": R["min_cuda"]}, "disk": self.s["container_disk_gb"],
                "mounts": {"persistent": {"size": self.s["volume_gb"], "path": "/workspace"}}, "ports": [f"{PORT}/http"], "env": env,
                "entrypoint": ["/bin/bash", "-c"], "cmd": [start]}

    def create(self):
        for card in self.s["cards"]:
            pr, av = card_price(self.c.cat, card)
            if pr is None or pr > card["ceiling"]:
                why = av if pr is None else f"${pr}/h is over the ceiling ${card['ceiling']}"
                self.log(f"skip {card['gpu']} {card['cloud']}: {why}"); continue
            with self.c.money_lock:
                committed = sum(p.worst(p.rate) for p in self.c.pods if p.rate and not p.dead) + sum(p.spent() for p in self.c.pods if p.dead)
                if committed + self.worst(pr) > self.c.cap:
                    self.log(f"skip {card['gpu']}: worst case ${self.worst(pr):.2f} + committed ${committed:.2f} > cap ${self.c.cap:.2f}"); continue
                if self.c.balance is not None and self.c.balance - (committed + self.worst(pr)) < R["balance_floor_usd"]:
                    self.log(f"skip {card['gpu']}: would leave the balance under ${R['balance_floor_usd']}"); continue
                deadline = time.time() + 60 * self.s["deadline_min"]
                for attempt in range(3):
                    s, r = rp("POST", "/pods", self.body(card, deadline))
                    if s in (200, 201) and r.get("id"):
                        self.id = r["id"]; self.t0 = time.time(); self.deadline = deadline
                        self.rate = max(float(r.get("costPerHr") or r.get("cost") or pr), pr); self.state = "booting"; self.card = card
                        self.log(f"CREATED {self.id} on {card['gpu']} {card['cloud']} at ${self.rate}/h; BILLING STARTED {now()} ET; deadline {time.strftime('%H:%M', time.localtime(deadline))} ET")
                        self.c.spend(f"create\t{self.name}\t{self.id}\t{card['gpu']}\t{card['cloud']}\t${self.rate}/h")
                        return True
                    self.log(f"create {card['gpu']} {card['cloud']} -> {s}: {str(r)[:200]}")
                    if s == 0 or s >= 500:
                        # the request may have gone through even though we got no answer: look for our pod by name before retrying
                        name = f"bakeoff-{self.c.run_id}-{self.name}"; time.sleep(5)
                        ls, lr = rp("GET", "/pods")
                        mine = [x for x in (lr if isinstance(lr, list) else lr.get("pods", []) if isinstance(lr, dict) else []) if x.get("name") == name]
                        if mine:
                            self.id = mine[0]["id"]; self.t0 = time.time(); self.deadline = deadline
                            self.rate = max(float(mine[0].get("costPerHr") or pr), pr); self.state = "booting"; self.card = card
                            self.log(f"CREATED (found after an unclear answer) {self.id} at ${self.rate}/h; BILLING STARTED {now()} ET")
                            self.c.spend(f"create\t{self.name}\t{self.id}\t{card['gpu']}\t{card['cloud']}\t${self.rate}/h\tfound-by-name")
                            return True
                    if s == 402: self.log("402: balance too low"); return False
                    if s in (400, 422): break
                    time.sleep(3 * (attempt + 1))
        self.state = "not-launched"; self.why = "no card under its ceiling could be created"; self.log(self.why); return False

    def url(self): return self.c.url_for(self)

    def call(self, method, path, body=None, timeout=60, raw=False, headers=None):
        return http(method, self.url() + path, body, {"X-Token": self.token, **(headers or {})}, timeout=timeout, raw=raw)

    def upload(self):
        songs = json.loads((self.c.songs / "songs.json").read_text())
        for s in songs:
            p = self.c.songs / s["file"]; size = p.stat().st_size; off = 0
            with open(p, "rb") as f:
                while off < size:
                    chunk = f.read(8 << 20)
                    st, r = self.call("PUT", f"/upload/{s['file']}?offset={off}", chunk, timeout=100)
                    if st == 409: off = r.get("have", 0); f.seek(off); continue
                    if st != 200: raise RuntimeError(f"upload {s['file']} at {off}: {st} {r}")
                    off = r["have"]
            st, r = self.call("POST", f"/upload_done/{s['file']}?sha256={s['sha256']}", timeout=100)
            if st != 200: raise RuntimeError(f"upload_done {s['file']}: {st} {r}")
        tmp = self.c.run_dir / "_songs.json"; tmp.write_text(json.dumps(songs))
        b = tmp.read_bytes(); st, r = self.call("PUT", "/upload/songs.json?offset=0", b, timeout=100)
        st, r = self.call("POST", f"/upload_done/songs.json?sha256={hashlib.sha256(b).hexdigest()}")
        if st != 200: raise RuntimeError(f"songs.json upload: {st} {r}")
        self.call("POST", "/inputs_complete"); self.uploaded = True; self.log(f"uploaded {len(songs)} songs (sha256 checked on the pod)")

    def pull(self, final=True):
        self.out.mkdir(parents=True, exist_ok=True)
        for _ in range(10):
            st, man = self.call("GET", "/manifest", timeout=100)
            if st == 200 and man.get("complete"): break
            time.sleep(10)
        if st != 200: self.log(f"manifest failed: {st}"); return False
        bad = 0; n = 0
        for f in man["files"]:
            dest = self.out / f["path"]; dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists() and f["sha256"] and sha256(dest) == f["sha256"]: continue
            part = dest.with_name(dest.name + ".part"); part.unlink(missing_ok=True); off = 0; t_file = time.time()
            while off < f["size"]:
                end = min(off + (32 << 20), f["size"]) - 1
                for attempt in range(4):
                    st, b = self.call("GET", "/file/" + urllib.request.quote(f["path"]), headers={"Range": f"bytes={off}-{end}"}, timeout=100, raw=True)
                    if st in (200, 206) and isinstance(b, bytes) and len(b) == end - off + 1: break
                    self.log(f"copy-back retry {attempt + 1} for {f['path']} at {off}: {st}"); time.sleep(5 * (attempt + 1))
                if st not in (200, 206) or not isinstance(b, bytes): break
                with open(part, "ab") as o: o.write(b)
                off += len(b)
                if not b: break
            if time.time() - t_file > 30: self.log(f"slow copy-back: {f['path']} ({f['size']} bytes) took {time.time() - t_file:.0f} s")
            if f["size"] == 0: part.write_bytes(b"")
            if part.exists() and (not f["sha256"] or sha256(part) == f["sha256"]): os.replace(part, dest); n += 1
            else: bad += 1; self.log(f"copy-back FAILED sha check: {f['path']}")
        st, logtxt = self.call("GET", "/log", timeout=100, raw=True)
        if st == 200: (self.out / "pod_logs.txt").write_bytes(logtxt)
        self.log(f"copied {n} new files ({len(man['files'])} listed), {bad} failed checks -> {self.out}")
        return bad == 0

    def terminate(self, why):
        if not self.id or self.dead: return
        self.log(f"TERMINATE {self.id}: {why}")
        for _ in range(5):
            s, r = rp("POST", f"/pods/{self.id}/action", {"action": "terminate"})
            if s in (200, 201, 202, 204, 404): break
            time.sleep(5)
        gone = False
        for _ in range(24):
            s, r = rp("GET", f"/pods/{self.id}")
            if s == 404 or (isinstance(r, dict) and r.get("status") in ("TERMINATED", "EXITED")): gone = True; break
            time.sleep(5)
        self.dead = True; self.why = self.why or why
        self.c.spend(f"terminate\t{self.name}\t{self.id}\t{(time.time() - self.t0) / 60:.1f} min\t${self.spent():.2f}\t{why}\tverified={'yes' if gone else 'NO - CHECK CONSOLE'}")
        self.log(f"pod gone: {'verified' if gone else 'NOT VERIFIED - check the RunPod console now'}; ~${self.spent():.2f}")

    def sig(self, st):
        f = dict(st.get("flags", {})); f.pop("progress.json", None)
        return json.dumps([f, st.get("progress"), st.get("inputs")], sort_keys=True)

    def watch(self):
        try:
            if not self.create(): return
        except Exception as e:
            self.log(f"create error: {e!r}"); self.state = "not-launched"; self.why = f"create error: {e!r}"
            if self.id: self.terminate("create error")
            return
        self.first_contact = None; self.last_change = time.time()
        try:
            while not self.dead:
                time.sleep(self.c.poll_s)
                el = (time.time() - self.t0) / 60
                if time.time() > self.deadline: 
                    self.log("deadline reached on the box clock"); self.pull(); self.terminate("deadline"); break
                try: st_code, st = self.call("GET", "/status", timeout=30)
                except Exception as e: st_code, st = 0, {"error": repr(e)}
                if st_code != 200:
                    if self.first_contact is None and el > R["first_contact_min"]: self.terminate(f"no answer from the pod for {el:.0f} min ({st_code})"); break
                    if self.first_contact and time.time() - self.last_change > 60 * R["no_progress_min"]: self.terminate(f"pod stopped answering ({st_code})"); break
                    continue
                if self.first_contact is None: self.first_contact = time.time(); self.log(f"first contact after {el:.1f} min")
                sg = self.sig(st)
                if sg != self.last_sig: self.last_sig, self.last_change = sg, time.time()
                elif time.time() - self.last_change > 60 * R["no_progress_min"]: self.pull(); self.terminate(f"no progress for {R['no_progress_min']} min"); break
                lanes = {}
                try: lanes = json.loads(st.get("flags", {}).get("lanes.json") or "{}")
                except Exception: pass
                for ln, v in lanes.items():
                    if ln in ("downloads", "runner", "inputs") or v.get("step") == "done" or str(v.get("step", "")).startswith("waiting"): continue
                    limit = R["env_step_min"] * 60
                    if ln.startswith("venv:"): limit = max(limit, M["venvs"].get(ln[5:], {}).get("timeout_s", 0) + 180)
                    if time.time() - v.get("since_epoch", time.time()) > limit:
                        self.log(f"setup step stuck: {ln}: {v.get('step')}"); self.pull(); self.terminate(f"setup step stuck > {limit / 60:.0f} min: {ln}"); break
                if self.dead: break
                if not self.uploaded and not st.get("failed"):
                    try: self.upload()
                    except Exception as e: self.log(f"upload problem (will retry): {e}")
                if st.get("failed"): self.log(f"pod FAILED: {st['failed']}"); self.why = f"FAILED: {st['failed']}"; self.pull(); self.terminate("pod reported FAILED"); break
                if st.get("done"):
                    self.log(f"DONE: {st['flags'].get('DONE')}"); ok = self.pull()
                    if ok: self.call("POST", "/ack")
                    self.state = "done"; self.terminate("finished" + ("" if ok else " (some copy-back checks failed)")); break
                prog = st.get("progress") or {}
                if int(el) % 5 == 0 and int(el) != getattr(self, "_last_print", -1):
                    self._last_print = int(el); self.log(f"{el:.0f} min, ${self.spent():.2f}: {prog.get('now') or st.get('phase', '')[:120]}")
        except Exception as e:
            self.log(f"watcher error: {e!r}"); self.terminate(f"launcher error: {e!r}")


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(4 << 20), b""): h.update(b)
    return h.hexdigest()


class Ctx:
    def __init__(self, a, run_dir, url_for, extra_env=None):
        self.a, self.run_dir, self.url_for = a, run_dir, url_for; self.run_id = run_dir.name
        self.log = Log(run_dir / "launcher.log"); self.kit = kit_b64(); self.cap = R["spend_cap_usd"]; self.poll_s = a.poll_s or R["poll_s"]
        self.songs = Path(a.songs); self.extra_env = extra_env or {}; self.money_lock = threading.Lock(); self.pods = []
        if len(self.kit) >= 128 * 1024: sys.exit(f"KIT_B64 is {len(self.kit) / 1024:.0f} KiB, over RunPod's 128 KiB env limit")

    def spend(self, line):
        with LOCK, open(self.run_dir / "spend.log", "a") as f: f.write(f"{now()} ET\t{line}\n")


def orchestrate(ctx):
    pods = pods_for(ctx.a)
    try: ctx.balance = balance()[0]
    except Exception as e: ctx.log(f"balance check failed: {e}"); ctx.balance = None
    if ctx.balance is not None and ctx.balance < R["balance_floor_usd"] + 1: sys.exit(f"balance ${ctx.balance:.2f} too low")
    ctx.cat = catalog()
    ctx.pods = [PodRun(p, ctx) for p in pods]
    ctx.log(f"run {ctx.run_id}: pods {[p.name for p in ctx.pods]}; cap ${ctx.cap}; balance {ctx.balance}")
    stop = threading.Event()

    def cap_timer():
        while not stop.is_set():
            tot = sum(p.spent() for p in ctx.pods)
            if tot >= ctx.cap - 0.05:
                ctx.log(f"SPEND CAP ${ctx.cap:.2f} reached (${tot:.2f}): terminating everything")
                for p in ctx.pods: p.terminate("spend cap")
                return
            time.sleep(10)
    threading.Thread(target=cap_timer, daemon=True).start()
    ths = []
    for p in ctx.pods:
        t = threading.Thread(target=p.watch); t.start(); ths.append(t); time.sleep(R["stagger_s"])
    def on_sig(*_): raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, on_sig)
    try:
        for t in ths: t.join()
    except KeyboardInterrupt:
        ctx.log("interrupted: terminating every pod")
        for p in ctx.pods: p.terminate("launcher interrupted")
    finally:
        stop.set()
        for p in ctx.pods:
            if p.id and not p.dead: p.terminate("launcher exiting")
        # last safety net: any pod on the account carrying this run's name that is still alive gets terminated
        try:
            ls, lr = rp("GET", "/pods")
            alive = [x for x in (lr if isinstance(lr, list) else lr.get("pods", []) if isinstance(lr, dict) else [])
                     if str(x.get("name", "")).startswith(f"bakeoff-{ctx.run_id}-") and x.get("desiredStatus") not in ("TERMINATED", "EXITED")]
            for x in alive:
                ctx.log(f"ORPHAN found {x['id']} {x.get('name')}: terminating")
                rp("POST", f"/pods/{x['id']}/action", {"action": "terminate"}); ctx.spend(f"orphan-terminate\t{x.get('name')}\t{x['id']}")
            if ls != 200: ctx.log(f"orphan check could not list pods ({ls}): CHECK THE RUNPOD CONSOLE")
        except Exception as e: ctx.log(f"orphan check failed: {e!r}: CHECK THE RUNPOD CONSOLE")
    rows = [{"pod": p.name, "id": p.id, "card": getattr(p, "card", {}).get("gpu"), "rate": p.rate, "minutes": round((time.time() - p.t0) / 60, 1) if p.t0 else 0,
             "usd": round(p.spent(), 2), "result": p.state, "why": p.why} for p in ctx.pods]
    (ctx.run_dir / "summary.json").write_text(json.dumps(rows, indent=2))
    ctx.log("SUMMARY " + json.dumps(rows))
    import csv
    allrows = []
    for p in ctx.pods:
        f = ctx.run_dir / p.name / p.name / "results.csv"
        if f.exists(): allrows += list(csv.DictReader(open(f)))
    if allrows:
        with open(ctx.run_dir / "results_all.csv", "w", newline="") as f:
            w = csv.DictWriter(f, list(allrows[0])); w.writeheader(); w.writerows(allrows)
    return rows


def cmd_go(a):
    if os.environ.get("BAKEOFF_GO") != "1" or not a.approved_by_taurean:
        sys.exit("refusing: needs env BAKEOFF_GO=1 AND --approved-by-taurean \"<his exact words>\" (agent relays don't count)")
    if cmd_preflight(a) != 0: sys.exit("refusing: preflight is NO-GO")
    run_dir = ROOT / "runs" / time.strftime("%Y%m%d-%H%M%S"); run_dir.mkdir(parents=True)
    (run_dir / "approval.txt").write_text(f"{now()} ET\n{a.approved_by_taurean}\n")
    ctx = Ctx(a, run_dir, lambda p: f"https://{p.id}-{PORT}.proxy.runpod.net")
    orchestrate(ctx)


def cmd_fake(a):
    import fake_runpod
    run_dir = ROOT / "runs" / ("fake-" + time.strftime("%Y%m%d-%H%M%S")); run_dir.mkdir(parents=True)
    srv = fake_runpod.start(run_dir / "fakepods", balance=a.fake_balance)
    os.environ["RUNPOD_API_KEY"] = os.environ.get("RUNPOD_API_KEY_FAKE", "fake-key")
    global API, GQL
    API, GQL = srv.api, srv.gql
    env = {"BK_FAKE_POD": "1", "BK_STUB_TOOLS": a.stub, "BK_FAKE_REUSE_VENVS": "1", "BK_FAKE_VENV_SRC": a.fake_venvs}
    ctx = Ctx(a, run_dir, lambda p: srv.url_for(p.id), env)
    try: rows = orchestrate(ctx)
    finally: srv.shutdown()
    print(json.dumps(rows, indent=2)); print("fake run folder:", run_dir)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["plan", "preflight", "fake", "go"])
    ap.add_argument("--songs"); ap.add_argument("--sam", action="store_true", help="SAM-Audio licence accepted: run it")
    ap.add_argument("--allow-r11-pro6000", action="store_true", help="let R1.1 fall back to an RTX PRO 6000 ($1.69/h)")
    ap.add_argument("--pods", default="", help="comma list to run a subset")
    ap.add_argument("--approved-by-taurean", default=""); ap.add_argument("--poll-s", type=float, default=0)
    ap.add_argument("--stub", default="bs-roformer,karaoke,mel-roformer,sam-audio,songformer,whisperx,music-flamingo,af-next,step-mini,moss-music,step-r11,megami,text2fx,llm2fx,fxnorm")
    ap.add_argument("--fake-balance", type=float, default=9.06)
    ap.add_argument("--fake-venvs", default="/workspace/audio-bakeoff-cputest/venvs", help="fake run: reuse these CPU venvs")
    a = ap.parse_args()
    sys.path.insert(0, str(HERE))
    sys.exit({"plan": cmd_plan, "preflight": cmd_preflight, "fake": cmd_fake, "go": cmd_go}[a.mode](a) or 0)
