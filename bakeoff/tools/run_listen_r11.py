#!/usr/bin/env python3
"""Step-Audio-R1.1 listener (system python of the stepfun2025/vllm image; stdlib only).
Follows the model card + stepfun-ai/Step-Audio-R1 stepaudior1vllm.py:
 - server: `vllm serve <weights> --served-model-name Step-Audio-R1.1 --trust-remote-code --interleave-mm-strings
   --chat-template <card template>` on 127.0.0.1:9999 INSIDE the pod (the RunPod proxy cuts requests at 100 s).
   One card instead of the card's 4: 80 GB -> --max-model-len 20480 --gpu-memory-utilization 0.95,
   96 GB -> 32768 / 0.90; --max-num-seqs 2. Started once, detached, reused by later calls.
 - client: audio cut into <=25 s WAV chunks, sent as input_audio base64 parts in a "human" turn, assistant turn
   pre-filled with "<think>\n" (continue_final_message), stop_token_ids [151665], skip_special_tokens false.
 - a song FAILS if the reply has no non-empty answer after </think>, or if the server counted no audio tokens.
   Never falls back to text-only."""
import argparse, base64, io, json, os, subprocess, sys, threading, time, urllib.request, wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import listen_common as LC

PORT = 9999; NAME = "Step-Audio-R1.1"; BASE = f"http://127.0.0.1:{PORT}"
HERE = Path(__file__).resolve().parent


def http(method, path, body=None, timeout=60):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r: return json.loads(r.read())


def gpu_mem_gib():
    try:
        o = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, check=True).stdout
        return int(o.split()[0]) / 1024
    except Exception:
        return 0


def settings():
    g = gpu_mem_gib()
    if g >= 90: return {"max_model_len": 32768, "gpu_memory_utilization": 0.90, "max_num_seqs": 2, "gpu_gib": round(g, 1)}
    return {"max_model_len": 20480, "gpu_memory_utilization": 0.95, "max_num_seqs": 2, "gpu_gib": round(g, 1)}


def server_up():
    try: http("GET", "/v1/models", timeout=5); return True
    except Exception: return False


def start_server(weights, logdir, cfg):
    if server_up(): return "already running"
    tmpl = HERE.parent / "prompts" / "step_r11_chat_template.jinja"
    cmd = ["vllm", "serve", str(weights), "--served-model-name", NAME, "--host", "127.0.0.1", "--port", str(PORT),
           "--trust-remote-code", "--interleave-mm-strings", "--tensor-parallel-size", "1",
           "--max-model-len", str(cfg["max_model_len"]), "--max-num-seqs", str(cfg["max_num_seqs"]),
           "--gpu-memory-utilization", str(cfg["gpu_memory_utilization"]), "--chat-template", str(tmpl)]
    Path(logdir).mkdir(parents=True, exist_ok=True)
    log = open(Path(logdir) / "vllm_server.log", "a")
    p = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    (Path(logdir) / "vllm_server.pid").write_text(str(p.pid))
    print("$", " ".join(cmd), flush=True)
    t = time.time()
    while time.time() - t < float(os.environ.get("R11_LOAD_TIMEOUT_S", "1500")):
        if p.poll() is not None:
            raise SystemExit(f"vllm serve exited rc={p.returncode}; see {logdir}/vllm_server.log")
        if server_up(): return f"started in {time.time() - t:.0f}s"
        time.sleep(5)
    p.kill(); raise SystemExit("vllm serve did not answer within the load timeout")


def wav_chunks(path, max_s=25.0):
    with wave.open(str(path), "rb") as w:
        sr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        per = int(max_s * sr); out = []
        for _ in range(0, n, per):
            frames = w.readframes(per)
            buf = io.BytesIO()
            with wave.open(buf, "wb") as o:
                o.setnchannels(ch); o.setsampwidth(sw); o.setframerate(sr); o.writeframes(frames)
            out.append(base64.b64encode(buf.getvalue()).decode())
    return out, n / sr


def ask(prompt, wav, max_tokens):
    chunks, secs = wav_chunks(wav)
    content = [{"type": "text", "text": prompt}] + [{"type": "input_audio", "input_audio": {"data": c, "format": "wav"}} for c in chunks]
    body = {"model": NAME, "messages": [{"role": "human", "content": content}, {"role": "assistant", "content": "<think>\n"}],
            "continue_final_message": True, "add_generation_prompt": False, "skip_special_tokens": False,
            "stop_token_ids": [151665], "max_tokens": max_tokens, "temperature": 0.7, "repetition_penalty": 1.0, "stream": False}
    t = time.time(); r = http("POST", "/v1/chat/completions", body, timeout=3600)
    text = r["choices"][0]["message"].get("content") or ""
    usage = r.get("usage", {})
    try: text_only = len(http("POST", "/tokenize", {"model": NAME, "prompt": prompt})["tokens"])
    except Exception: text_only = None
    meta = {"chunks_25s": len(chunks), "seconds_sent": round(secs, 2), "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"), "text_only_prompt_tokens": text_only,
            "audio_tokens": (usage.get("prompt_tokens") or 0) - (text_only or 0) if text_only else None,
            "finish_reason": r["choices"][0].get("finish_reason"), "request_seconds": round(time.time() - t, 1),
            "generation": {k: body[k] for k in ("max_tokens", "temperature", "repetition_penalty", "stop_token_ids")}}
    return text, meta


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--songs-file", required=True); ap.add_argument("--pod-out", required=True)
    ap.add_argument("--model-root", required=True); ap.add_argument("--code-root", default=""); ap.add_argument("--smoke", type=int, default=0)
    ap.add_argument("--logdir", default=os.environ.get("BK_LOGDIR", "/workspace/bk/state/logs"))
    a = ap.parse_args()
    weights = Path(a.model_root) / "hf" / "stepfun-ai" / "Step-Audio-R1.1"
    if not (weights / "config.json").exists(): raise SystemExit(f"weights missing: {weights}")
    cfg = settings(); how = start_server(weights, a.logdir, cfg); print("server:", how, cfg, flush=True)
    songs = LC.songs_list(a.songs_file); results = {}

    def one(s):
        out = Path(s["out"]); meta = {"tool": "step-r11", "model": "stepfun-ai/Step-Audio-R1.1", "song_id": s["id"],
                                      "audio_file": s["listen_wav"], "seconds": s["seconds"], "server": cfg}
        prompt = ""
        try:
            prompt, used = LC.build_prompt(a.pod_out, s["id"], s["seconds"]); meta["measurements_used"] = used
            est = int(25 * s["seconds"]) + 1600
            mt = 4000 if a.smoke else max(1024, min(10000, cfg["max_model_len"] - est - 256))
            text, m = ask(prompt, s["listen_wav"], mt); meta.update(m)
            think, sep, answer = text.partition("</think>")
            meta["thinking_chars"] = len(think); meta["has_answer_after_think"] = bool(sep and answer.strip())
            if not meta["has_answer_after_think"]:
                raise RuntimeError(f"no answer after </think> (finish_reason={m.get('finish_reason')}, {m.get('completion_tokens')} tokens)")
            if not m.get("audio_tokens") or m["audio_tokens"] < 5 * s["seconds"]:
                raise RuntimeError(f"server counted too few audio tokens ({m.get('audio_tokens')}) for {s['seconds']:.0f}s of audio")
            obj = LC.parse_json(answer)
            results[s["id"]] = LC.save(out, s["id"], "step-r11", text, obj, meta, prompt)
        except Exception as e:
            import traceback
            meta["error"] = traceback.format_exc(); LC.save(out, s["id"], "step-r11", "", None, meta, prompt); results[s["id"]] = False
        print(s["id"], "ok" if results[s["id"]] else "FAILED", flush=True)

    sem = threading.Semaphore(cfg["max_num_seqs"]); ths = []
    for s in songs:
        def run(s=s):
            with sem: one(s)
        th = threading.Thread(target=run); th.start(); ths.append(th)
    for th in ths: th.join()
    sys.exit(0 if any(results.values()) else 1)


if __name__ == "__main__":
    main()
