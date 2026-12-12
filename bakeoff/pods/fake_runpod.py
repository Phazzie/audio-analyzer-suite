#!/usr/bin/env python3
"""fake_runpod.py - a local stand-in for the RunPod REST/GraphQL API, for `launch_pods.py fake`.
POST /pods really runs the create body's start command (bash -c, same env incl. KIT_B64) as a local process group with
BK=<run>/fakepods/<id>/bk, so the REAL kit boots: pod server, watchdog (told it is fake: never calls RunPod), lanes,
downloads, installs (reused CPU venvs), runner, validator. Terminate kills the process group. Prices/stock come from the
saved read-only catalog snapshot. Nothing here talks to RunPod."""
import json, os, secrets, signal, socket, subprocess, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CAT = json.loads((ROOT / "research" / "runpod_gpu_catalog_2026-12-09.json").read_text())


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class Fake:
    def __init__(self, root, balance):
        self.root = Path(root); self.root.mkdir(parents=True, exist_ok=True); self.pods = {}; self.balance = balance
        self.lock = threading.Lock(); self.log = open(self.root / "fake_api.log", "a")

    def say(self, m): self.log.write(time.strftime("%H:%M:%S ") + m + "\n"); self.log.flush()

    def create(self, body):
        pid = "fake" + secrets.token_hex(4); port = free_port(); bk = self.root / pid / "bk"; bk.mkdir(parents=True)
        g = next((x for x in CAT["gpus"] if x["id"] == body["gpu"]["id"]), None)
        if not g: return 400, {"error": "unknown gpu"}
        price = g["price"][body["cloud"].lower()]
        env = dict(os.environ); env.update(body["env"]); env.update(BK=str(bk), WORKER_PORT=str(port), RUNPOD_POD_ID=pid, RUNPOD_API_KEY="fake-pod-key")
        env.pop("HF_TOKEN", None) if not body["env"].get("HF_TOKEN") else None
        cmd = body["cmd"][0].replace("exec sleep infinity", "exec sleep 86400")
        p = subprocess.Popen(body["entrypoint"] + [cmd], env=env, start_new_session=True,
                             stdout=open(self.root / pid / "container.log", "w"), stderr=subprocess.STDOUT)
        with self.lock: self.pods[pid] = {"id": pid, "name": body["name"], "proc": p, "port": port, "status": "RUNNING", "costPerHr": price, "t0": time.time(), "body_gpu": body["gpu"]["id"]}
        self.say(f"create {pid} {body['name']} {body['gpu']['id']} {body['cloud']} ${price}/h port {port}")
        return 201, {"id": pid, "name": body["name"], "costPerHr": price, "desiredStatus": "RUNNING"}

    def terminate(self, pid):
        with self.lock: p = self.pods.get(pid)
        if not p: return 404, {"error": "not found"}
        if p["status"] != "TERMINATED":
            try: os.killpg(p["proc"].pid, signal.SIGTERM); time.sleep(1); os.killpg(p["proc"].pid, signal.SIGKILL)
            except ProcessLookupError: pass
            # also kill the pod's detached children (boot.sh used setsid)
            subprocess.run(["pkill", "-f", str(self.root / pid / "bk")], check=False)
            p["status"] = "TERMINATED"; self.balance -= (time.time() - p["t0"]) / 3600 * p["costPerHr"]
            self.say(f"terminate {pid}")
        return 200, {}

    def url_for(self, pid): return f"http://127.0.0.1:{self.pods[pid]['port']}"


def start(root, balance=9.06):
    f = Fake(root, balance)

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, code, obj):
            b = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def _body(self):
            n = int(self.headers.get("Content-Length") or 0); return json.loads(self.rfile.read(n) or b"{}")
        def do_GET(self):
            if not self.headers.get("Authorization", "").startswith("Bearer "): return self._send(401, {"error": "no key"})
            if self.path.startswith("/v2/catalog/gpus"): return self._send(200, CAT)
            if self.path == "/v2/pods": return self._send(200, [{"id": p["id"], "name": p["name"], "desiredStatus": p["status"]} for p in f.pods.values() if p["status"] != "TERMINATED"])
            if self.path.startswith("/v2/pods/"):
                p = f.pods.get(self.path.split("/")[3])
                return self._send(404, {"error": "not found"}) if not p else self._send(200, {"id": p["id"], "status": p["status"], "costPerHr": p["costPerHr"]})
            self._send(404, {"error": "?"})
        def do_POST(self):
            if not self.headers.get("Authorization", "").startswith("Bearer "): return self._send(401, {"error": "no key"})
            b = self._body()
            if self.path == "/graphql":
                spend = sum(p["costPerHr"] for p in f.pods.values() if p["status"] == "RUNNING")
                return self._send(200, {"data": {"myself": {"clientBalance": round(f.balance, 2), "currentSpendPerHr": spend}}})
            if self.path == "/v2/pods": return self._send(*f.create(b))
            if self.path.startswith("/v2/pods/") and self.path.endswith("/action"):
                return self._send(*f.terminate(self.path.split("/")[3])) if b.get("action") == "terminate" else self._send(400, {})
            self._send(404, {"error": "?"})

    port = free_port(); srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    f.api = f"http://127.0.0.1:{port}/v2"; f.gql = f"http://127.0.0.1:{port}/graphql"
    def shutdown():
        for pid in list(f.pods): f.terminate(pid)
        srv.shutdown()
    f.shutdown = shutdown
    return f
