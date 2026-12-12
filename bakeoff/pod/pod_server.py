#!/usr/bin/env python3
"""pod_server.py - runs ON THE POD, started first by boot.sh (stdlib only, system python3).

The box talks to the pod only through this server, over https://<podid>-<port>.proxy.runpod.net.
Every request needs header X-Token == $WORKER_TOKEN (bad token -> 403 {"error":"bad token"}, so the box can tell it
apart from a Cloudflare 403/1010). Pods never connect to the box.

  GET  /status                      phase, state flags, progress, failures, deadline, log tail
  GET  /log                         tails of boot.log, install logs, runner log
  PUT  /upload/<name>?offset=N      append one chunk of an input song (offset must equal bytes already received)
  POST /upload_done/<name>?sha256=H verify the whole file's sha256, then move it into inputs/ (409 on mismatch)
  GET  /manifest                    every result file under out/: {path,size,sha256}; "complete": false while hashing
  GET  /file/<rel path under out/>  stream one result file; honours "Range: bytes=a-b" so big files come in pieces
  POST /ack                         box says "everything pulled and verified" -> state/ACK (boot.sh then self-terminates)

Proxy limits this is built around: 100 s per request until the first byte, ~100 MB request bodies. So uploads are
8 MB chunks and downloads are ranged.
"""
import argparse, hashlib, hmac, json, os, re, threading, time, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

ROOT = "/workspace/bk"
SAFE = re.compile(r"^[A-Za-z0-9._-]{1,120}$")
_hash_cache = {}           # rel -> (size, mtime, sha256)
_hash_lock = threading.Lock()


def tail(path, n_bytes=8000):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2); size = f.tell(); f.seek(max(0, size - n_bytes)); return f.read().decode(errors="replace")
    except OSError:
        return ""


def sha256_file(p, bufsize=4 << 20):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            b = f.read(bufsize)
            if not b: break
            h.update(b)
    return h.hexdigest()


def state_flags(root):
    st = os.path.join(root, "state"); flags = {}
    if os.path.isdir(st):
        for n in sorted(os.listdir(st)):
            p = os.path.join(st, n)
            if n.endswith((".log", ".pid")) or os.path.isdir(p): continue
            if os.path.getsize(p) < 4000:
                flags[n] = open(p, errors="replace").read().strip()[:800]
            else:
                flags[n] = f"<{os.path.getsize(p)} bytes>"
    return flags


def status(root, t0):
    flags = state_flags(root)
    prog = {}
    pp = os.path.join(root, "state", "progress.json")
    if os.path.exists(pp):
        try: prog = json.load(open(pp))
        except Exception: prog = {"error": "progress.json unreadable (being written)"}
    lines = [l for l in tail(os.path.join(root, "state", "boot.log"), 20000).splitlines() if l.strip()]
    inputs = {}
    ind = os.path.join(root, "inputs")
    if os.path.isdir(ind):
        for n in sorted(os.listdir(ind)):
            p = os.path.join(ind, n)
            if os.path.isfile(p): inputs[n] = os.path.getsize(p)
    return {"server": "bakeoff-pod/2", "pod_id": os.environ.get("RUNPOD_POD_ID", ""), "uptime_s": round(time.time() - t0),
            "deadline_epoch": float(os.environ.get("DEADLINE_EPOCH", "0") or 0), "now_epoch": time.time(),
            "phase": lines[-1][:300] if lines else "(no boot.log yet)", "flags": flags, "progress": prog,
            "failed": flags.get("FAILED"), "done": "DONE" in flags, "inputs": inputs,
            "log_tail": "\n".join(lines[-30:])}


def manifest(root, budget_s=60):
    out = os.path.join(root, "out"); files = []; complete = True; t = time.time()
    for dp, dn, fn in os.walk(out):
        dn.sort()
        for n in sorted(fn):
            if n.endswith(".part"): continue
            p = os.path.join(dp, n); rel = os.path.relpath(p, out)
            try: s = os.stat(p)
            except OSError: continue
            with _hash_lock: c = _hash_cache.get(rel)
            if c and c[0] == s.st_size and c[1] == s.st_mtime:
                files.append({"path": rel, "size": s.st_size, "sha256": c[2]}); continue
            if time.time() - t > budget_s:
                complete = False; files.append({"path": rel, "size": s.st_size, "sha256": None}); continue
            h = sha256_file(p)
            with _hash_lock: _hash_cache[rel] = (s.st_size, s.st_mtime, h)
            files.append({"path": rel, "size": s.st_size, "sha256": h})
    return {"complete": complete, "done": os.path.exists(os.path.join(root, "state", "DONE")), "files": files}


def handler(root, token, t0):
    out_root = os.path.realpath(os.path.join(root, "out"))

    class H(BaseHTTPRequestHandler):
        server_version = "bakeoff-pod/2"
        protocol_version = "HTTP/1.1"
        def log_message(self, *a): pass

        def _send(self, code, body, ctype="application/json", extra=None):
            b = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode()
            self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b)))
            for k, v in (extra or {}).items(): self.send_header(k, v)
            self.end_headers(); self.wfile.write(b)

        def _auth(self):
            if not hmac.compare_digest(self.headers.get("X-Token", ""), token):
                n = int(self.headers.get("Content-Length") or 0)
                if n: self.rfile.read(min(n, 1 << 20))
                self._send(403, {"error": "bad token"}); return False
            return True

        def _split(self):
            u = urllib.parse.urlparse(self.path); return u.path, dict(urllib.parse.parse_qsl(u.query))

        def do_GET(self):
            if not self._auth(): return
            path, q = self._split()
            if path == "/status": return self._send(200, status(root, t0))
            if path == "/log":
                txt = ""
                logs = [os.path.join(root, "state", "boot.log"), os.path.join(root, "state", "runner.log")]
                ld = os.path.join(root, "state", "logs")
                if os.path.isdir(ld): logs += [os.path.join(ld, n) for n in sorted(os.listdir(ld))]
                for p in logs:
                    if os.path.exists(p): txt += f"===== {os.path.relpath(p, root)}\n{tail(p, 60000)}\n"
                return self._send(200, txt or "(no logs yet)", "text/plain; charset=utf-8")
            if path == "/manifest": return self._send(200, manifest(root))
            if path.startswith("/file/"):
                rel = urllib.parse.unquote(path[len("/file/"):])
                p = os.path.realpath(os.path.join(out_root, rel))
                if not p.startswith(out_root + os.sep) or not os.path.isfile(p):
                    return self._send(404, {"error": "no such file", "path": rel})
                size = os.path.getsize(p); start, end = 0, size - 1; code = 200
                rng = self.headers.get("Range", "")
                m = re.match(r"bytes=(\d+)-(\d*)$", rng)
                if m:
                    start = int(m.group(1)); end = min(int(m.group(2)) if m.group(2) else size - 1, size - 1); code = 206
                    if start > end and size > 0: return self._send(416, {"error": "bad range", "size": size})
                n = max(0, end - start + 1)
                self.send_response(code); self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(n)); self.send_header("Accept-Ranges", "bytes")
                if code == 206: self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.end_headers()
                with open(p, "rb") as f:
                    f.seek(start); left = n
                    while left > 0:
                        b = f.read(min(1 << 20, left))
                        if not b: break
                        self.wfile.write(b); left -= len(b)
                return
            return self._send(404, {"error": "unknown path"})

        def do_PUT(self):
            if not self._auth(): return
            path, q = self._split()
            n = int(self.headers.get("Content-Length") or 0)
            if not path.startswith("/upload/"): self.rfile.read(n); return self._send(404, {"error": "unknown path"})
            name = path[len("/upload/"):]
            if not SAFE.match(name): self.rfile.read(n); return self._send(400, {"error": "bad name"})
            d = os.path.join(root, "inputs", ".incoming"); os.makedirs(d, exist_ok=True)
            part = os.path.join(d, name)
            have = os.path.getsize(part) if os.path.exists(part) else 0
            off = int(q.get("offset", "0"))
            body = self.rfile.read(n)
            if off == 0 and have:   # restart from scratch
                os.remove(part); have = 0
            if off != have: return self._send(409, {"error": "offset mismatch", "have": have})
            with open(part, "ab") as f: f.write(body)
            return self._send(200, {"have": have + len(body)})

        def do_POST(self):
            if not self._auth(): return
            path, q = self._split()
            n = int(self.headers.get("Content-Length") or 0)
            if n: self.rfile.read(n)
            if path.startswith("/upload_done/"):
                name = path[len("/upload_done/"):]
                if not SAFE.match(name): return self._send(400, {"error": "bad name"})
                part = os.path.join(root, "inputs", ".incoming", name)
                if not os.path.exists(part): return self._send(404, {"error": "nothing uploaded"})
                h = sha256_file(part)
                if h != q.get("sha256", ""):
                    os.remove(part); return self._send(409, {"error": "sha256 mismatch", "got": h})
                os.replace(part, os.path.join(root, "inputs", name))
                return self._send(200, {"ok": True, "sha256": h})
            if path == "/inputs_complete":
                open(os.path.join(root, "state", "INPUTS_COMPLETE"), "w").write(time.strftime("%H:%M:%S"))
                return self._send(200, {"ok": True})
            if path == "/ack":
                open(os.path.join(root, "state", "ACK"), "w").write(time.strftime("%H:%M:%S"))
                return self._send(200, {"ok": True})
            return self._send(404, {"error": "unknown path"})
    return H


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=ROOT); ap.add_argument("--port", type=int, default=8188)
    a = ap.parse_args()
    token = os.environ.get("WORKER_TOKEN") or raise_exit("WORKER_TOKEN not set")
    for d in ("state", "inputs", "out"): os.makedirs(os.path.join(a.root, d), exist_ok=True)
    srv = None
    for _ in range(60):
        try: srv = ThreadingHTTPServer(("0.0.0.0", a.port), handler(a.root, token, time.time())); break
        except OSError as e: print("port busy, retry:", e, flush=True); time.sleep(1)
    if srv is None: raise SystemExit(f"could not bind :{a.port}")
    open(os.path.join(a.root, "state", "pod_server.pid"), "w").write(str(os.getpid()))
    print(time.strftime("%H:%M:%S"), f"pod server up on :{a.port}", flush=True)
    srv.serve_forever(poll_interval=0.25)


def raise_exit(msg):
    raise SystemExit(msg)


if __name__ == "__main__":
    main()
