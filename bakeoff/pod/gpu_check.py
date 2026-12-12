#!/usr/bin/env python3
"""gpu_check.py - ON THE POD. Proves the rented card works with OUR software before the long downloads finish, so a
bad card costs minutes, not the whole deadline. Writes state/GPU_OK or state/GPU_FAILED (boot marks the pod FAILED).
  --python <venv python>  : nvidia-smi + a CUDA matmul in that venv + the card's sm_XX is in torch's arch list
  --vllm                  : (Step-Audio-R1.1 pod, system python of the vLLM image) the same torch check, then a real
                            `vllm serve facebook/opt-125m` on this card (kernels, CUDA graphs) and one completion."""
import argparse, json, os, signal, subprocess, sys, time, urllib.request
from pathlib import Path

BK = Path(os.environ.get("BK", "/workspace/bk")); ST = BK / "state"
TORCH_CHECK = r"""
import torch, json
assert torch.cuda.is_available(), "torch sees no CUDA device"
cap = torch.cuda.get_device_capability(0); arch = f"sm_{cap[0]}{cap[1]}"
archs = torch.cuda.get_arch_list()
ok_arch = arch in archs or any(a.startswith("compute_") and int(a.split("_")[1]) <= cap[0]*10+cap[1] for a in archs)
x = torch.randn(4096, 4096, device="cuda", dtype=torch.float16); y = (x @ x).float().sum().item()
free, total = torch.cuda.mem_get_info()
print(json.dumps({"device": torch.cuda.get_device_name(0), "arch": arch, "torch": torch.__version__, "cuda": torch.version.cuda,
                  "arch_supported": ok_arch, "matmul_finite": y == y, "mem_total_gib": round(total / 2**30, 1), "mem_free_gib": round(free / 2**30, 1)}))
"""


def torch_check(py):
    smi = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"], capture_output=True, text=True, timeout=60)
    if smi.returncode: raise RuntimeError(f"nvidia-smi failed: {smi.stderr[:300]}")
    r = subprocess.run([py, "-c", TORCH_CHECK], capture_output=True, text=True, timeout=300)
    if r.returncode: raise RuntimeError(f"torch CUDA check failed: {r.stderr[-800:]}")
    info = json.loads(r.stdout.strip().splitlines()[-1]); info["nvidia_smi"] = smi.stdout.strip()
    if not info["arch_supported"]: raise RuntimeError(f"this torch build has no kernels for {info['arch']}: {info}")
    if not info["matmul_finite"]: raise RuntimeError("matmul produced NaN")
    return info


def vllm_check(model_dir):
    log = open(ST / "logs" / "gpu_check_vllm.log", "w")
    p = subprocess.Popen(["vllm", "serve", str(model_dir), "--host", "127.0.0.1", "--port", "9998", "--max-model-len", "512",
                          "--gpu-memory-utilization", "0.25", "--served-model-name", "opt"], stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        t = time.time()
        while time.time() - t < 600:
            if p.poll() is not None: raise RuntimeError(f"vllm serve exited rc={p.returncode} (see logs/gpu_check_vllm.log)")
            try: urllib.request.urlopen("http://127.0.0.1:9998/v1/models", timeout=5); break
            except Exception: time.sleep(5)
        else: raise RuntimeError("vllm serve (opt-125m) not up in 10 min")
        req = urllib.request.Request("http://127.0.0.1:9998/v1/completions", data=json.dumps({"model": "opt", "prompt": "The capital of France is", "max_tokens": 8}).encode(),
                                     headers={"Content-Type": "application/json"})
        txt = json.loads(urllib.request.urlopen(req, timeout=120).read())["choices"][0]["text"]
        return {"vllm_serve_seconds": round(time.time() - t), "sample": txt}
    finally:
        try: os.killpg(p.pid, signal.SIGTERM); p.wait(30)
        except Exception:
            try: os.killpg(p.pid, signal.SIGKILL)
            except Exception: pass


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--python", default=sys.executable); ap.add_argument("--vllm", action="store_true")
    ap.add_argument("--opt-dir", default=str(BK / "models" / "hf" / "facebook" / "opt-125m"))
    a = ap.parse_args(); (ST / "logs").mkdir(parents=True, exist_ok=True)
    try:
        info = torch_check(a.python)
        if a.vllm:
            t = time.time()
            while not (ST / "assets" / "opt-125m.ok").exists():
                if (ST / "assets" / "opt-125m.failed").exists() or time.time() - t > 900: raise RuntimeError("opt-125m test model not downloaded")
                time.sleep(3)
            info.update(vllm_check(a.opt_dir))
        (ST / "GPU_OK").write_text(json.dumps(info)); print("GPU_OK", json.dumps(info), flush=True)
    except Exception as e:
        (ST / "GPU_FAILED").write_text(str(e)[:2000]); print("GPU_FAILED", e, flush=True); sys.exit(1)


if __name__ == "__main__":
    main()
