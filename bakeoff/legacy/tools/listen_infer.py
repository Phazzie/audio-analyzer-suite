#!/usr/bin/env python3
"""Listen to one song with a bake-off listening model and write a report.

The prompt asks for plain-language notes and specific number suggestions.
Some models have limits (Gemma 4 officially accepts 30 seconds of audio).
"""
from __future__ import annotations

import argparse
import json
import sys
import traceback
from pathlib import Path

PROMPT = """Listen to this song and write a short, plain-language report for a producer who does not use technical audio jargon.

Cover:
1. What you hear (voice, drums, bass, other instruments) and what stands out.
2. What is too loud, too quiet, too dull, or too harsh.
3. Concrete setting suggestions for a simple web music editor: volume, low/mid/high tone, and compression, as numbers (for example: vocals volume -2 dB, low tone +1 dB).
4. Anything else that would help the mix.

Be specific. Use numbers. Avoid unexplained jargon.
"""


def maybe_trim(path: Path, out_dir: Path, tool: str, max_seconds: float | None) -> tuple[Path, str]:
    note = ""
    if not max_seconds:
        return path, note
    try:
        import soundfile as sf
        info = sf.info(str(path))
        if info.duration <= max_seconds + 0.05:
            return path, note
        import numpy as np
        audio, sr = sf.read(str(path), always_2d=True)
        n = int(max_seconds * sr)
        clipped = out_dir / f"input_first_{int(max_seconds)}s.wav"
        sf.write(str(clipped), audio[:n], sr)
        note = (
            f"{tool} official audio window is {int(max_seconds)} seconds. "
            f"The song is {info.duration:.1f} seconds; only the first {int(max_seconds)} seconds were sent."
        )
        return clipped, note
    except Exception as e:
        return path, f"could not trim audio ({e}); sending the original file"


def try_transformers(model_dir: Path, audio_path: Path, prompt: str) -> str:
    import torch
    from transformers import AutoProcessor, AutoModelForCausalLM, AutoModel, AutoConfig
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.bfloat16 if device == "cuda" else torch.float32
    processor = AutoProcessor.from_pretrained(str(model_dir), trust_remote_code=True)
    # Try a few model classes; custom code models often need trust_remote_code.
    last_err = None
    model = None
    for loader in (AutoModelForCausalLM, AutoModel):
        try:
            model = loader.from_pretrained(
                str(model_dir), trust_remote_code=True, torch_dtype=dtype, device_map="auto",
            )
            break
        except Exception as e:
            last_err = e
    if model is None:
        raise RuntimeError(f"Could not load model from {model_dir}: {last_err}")
    model.eval()
    # Many audio-language processors accept text + audio in a chat or processor call.
    # Try the most common patterns and fall back clearly.
    try:
        import soundfile as sf
        audio, sr = sf.read(str(audio_path), always_2d=False)
        if getattr(audio, "ndim", 1) > 1:
            audio = audio.mean(axis=1)
    except Exception:
        audio, sr = None, None

    if hasattr(processor, "apply_chat_template"):
        try:
            conv = [{"role": "user", "content": [
                {"type": "audio", "path": str(audio_path)},
                {"type": "text", "text": prompt},
            ]}]
            inputs = processor.apply_chat_template(conv, add_generation_prompt=True, tokenize=True, return_dict=True, return_tensors="pt")
            inputs = {k: v.to(model.device) if hasattr(v, "to") else v for k, v in inputs.items()}
            out = model.generate(**inputs, max_new_tokens=800)
            text = processor.batch_decode(out, skip_special_tokens=True)[0]
            return text
        except Exception:
            pass

    if audio is not None and hasattr(processor, "__call__"):
        try:
            inputs = processor(text=prompt, audio=audio, sampling_rate=sr, return_tensors="pt")
            inputs = {k: v.to(model.device) if hasattr(v, "to") else v for k, v in inputs.items()}
            out = model.generate(**inputs, max_new_tokens=800)
            if hasattr(processor, "batch_decode"):
                return processor.batch_decode(out, skip_special_tokens=True)[0]
            return processor.decode(out[0], skip_special_tokens=True)
        except Exception as e:
            last_err = e
    raise RuntimeError(f"No working generate path for {model_dir}: {last_err}")


def try_vllm(model_dir: Path, audio_path: Path, prompt: str) -> str:
    from vllm import LLM, SamplingParams
    llm = LLM(model=str(model_dir), trust_remote_code=True, max_model_len=32768)
    # vLLM audio APIs vary by version; try a simple multimodal prompt first.
    try:
        outputs = llm.generate(
            [{
                "prompt": prompt,
                "multi_modal_data": {"audio": str(audio_path)},
            }],
            SamplingParams(max_tokens=800, temperature=0.2),
        )
        return outputs[0].outputs[0].text
    except Exception:
        outputs = llm.generate([prompt], SamplingParams(max_tokens=800, temperature=0.2))
        return "NOTE: vLLM accepted a text-only prompt; audio may not have been consumed.\n" + outputs[0].outputs[0].text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tool", required=True)
    ap.add_argument("--song", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--tokenizer", default="")
    ap.add_argument("--prefer-vllm", action="store_true")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    model_dir = Path(args.model)
    if not model_dir.exists():
        print(f"model path not found: {model_dir}", file=sys.stderr)
        sys.exit(2)

    max_seconds = 30.0 if args.tool == "gemma4" else None
    audio_path, limit_note = maybe_trim(Path(args.song), out, args.tool, max_seconds)
    errors = []
    text = None
    used = None

    if args.prefer_vllm:
        try:
            text = try_vllm(model_dir, audio_path, PROMPT)
            used = "vllm"
        except Exception as e:
            errors.append(f"vllm: {e}\n{traceback.format_exc()}")

    if text is None:
        try:
            text = try_transformers(model_dir, audio_path, PROMPT)
            used = "transformers"
        except Exception as e:
            errors.append(f"transformers: {e}\n{traceback.format_exc()}")

    report = {
        "tool": args.tool,
        "model": str(model_dir),
        "backend": used,
        "limit_note": limit_note or None,
        "prompt": PROMPT,
        "text": text,
        "errors": errors or None,
    }
    (out / "listen_report.json").write_text(json.dumps(report, indent=2))
    (out / "report.txt").write_text((limit_note + "\n\n" if limit_note else "") + (text or "MODEL FAILED\n" + "\n".join(errors)))
    if text is None:
        print("listen failed; see report.txt", file=sys.stderr)
        sys.exit(1)
    print("wrote", out / "report.txt", "via", used)


if __name__ == "__main__":
    main()
