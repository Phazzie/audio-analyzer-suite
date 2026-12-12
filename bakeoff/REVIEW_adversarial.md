# Adversarial review: what would waste money or produce nothing

Reviewer: adversarial sub-agent (Grok Bot executor). Wed Dec 9, 2026, about 2:20–3:10 PM ET.
Scope: everything in `/workspace/audio-bakeoff` (pods/, tools/, install/, scripts/, run_bakeoff.py, manifest.json, prompts/, PARALLEL_PODS.md), plus the two earlier reviews (MV Render Operator's file and MV Editor's nine points).

Ground rules I followed: read-only. No pods launched. No RunPod create, start, or stop calls. No plan files edited. To check upstream code I shallow-cloned the real repos into a scratch folder (`/workspace/audio-bakeoff-adversarial-scratch/`). I also read the Hugging Face model cards and file lists, checked gating with the box's HF token, inspected the StepFun Docker image config on Docker Hub, and checked PyPI for wheels.

**One thing I touched by accident:** I ran `scripts/download_weights.py --dry-run --only beat-this` with scratch paths to see whether it crashes. Even with `--dry-run`, the script rewrites `research/download_dry_run.json`. That file now holds my small beat-this-only dry run instead of the old one. It is a throwaway artifact. Nothing downloaded and nothing else changed.

---

## Plain-English words used below

- **Pod**: a rented computer with a graphics card, billed by the minute.
- **Stems**: the separate parts of a song, like vocals, bass, drums, and "other."
- **Wrapper / runner script**: our small script that calls each tool. Most of the problems below are in these, not in the tools themselves.
- **"Status ok" with no output (a false success)**: the script exits as if it worked but saves nothing useful. These are the worst failures, because the results table lies.
- **Checkpoint / weights**: the trained model files a tool needs. Without them the tool does nothing.
- **Gated**: you have to click "accept" on Hugging Face before the files will download. Until then the download returns 403, which means refused.
- **Reference song**: a finished song you want yours to sound like. You've said no to these.
- **Venv**: a separate software install for one tool, so tools don't break each other.
- **CUDA / cu124 / cu128 / sm_120**: the graphics-card software version, and the chip generation it has to support. The RTX PRO 6000 is Blackwell (sm_120) and needs CUDA 12.8 (cu128) or newer.
- **vLLM**: a fast server program for running big AI models. Step-Audio-R1.1 needs StepFun's custom build of it.
- **LUFS / true peak**: loudness on the scale streaming services use, and the real top of the waveform. You need true peak to set a limiter safely, meaning so the song doesn't distort.

---

## Bottom line

As written, **a launch today produces almost nothing**, and the results table would mark many tools "ok" that saved nothing. Pod plumbing aside (MV Render Operator is right that pods would sit idle with no way in or out), I checked every tool against its real code:

- **Produce nothing as wired (crash or fake success):** Beat This!, SongFormer, SAM-Audio, StemFX, dasp, FxNorm, MEGAMI, LLM2Fx, All-In-One, band-energy check, Step-Audio-2-mini, Step-Audio-R1.1, MOSS-Music. Music Flamingo and AF-Next will very likely fail too.
- **Work as wired:** BS-RoFormer, Mel-RoFormer, Demucs 4, librosa, the loudness meter (thin), and Text2FX (but mono, with hard-coded prompts).
- **Biggest expectation problem:** the promise was "a mixed copy of the song **plus the exact settings it used**." After checking the code, **only Text2FX and LLM2Fx output settings (knob numbers)**. MEGAMI and FxNorm output a mixed WAV with **no settings at all**, because they're neural black boxes. StemFX outputs per-part settings, but **only by copying a reference song**, so it can't follow your no-reference rule.

---

## Answers to the seven questions (a–g)

### (a) LLM2Fx: what it actually needs, settled
Evidence: `github.com/SonyResearch/LLM2Fx` cloned. The repo has two folders.

1. **`llm2fx-1` (the 2025 paper, the part that can run).** It's a single script, `llm2fx/inference/text2fx/run_llm.py`. It loads an ordinary text chat model from Hugging Face; nothing is trained for it. The allowed choices are `meta-llama/Llama-3.2-1B/3B-Instruct`, `Llama-3.1-8B-Instruct`, `Llama-3.3-70B-Instruct` (4-bit), or `mistralai/Mistral-7B-Instruct-v0.3`, which is the default.
   - **Input:** a describing word plus an instrument name ("warm" + "guitar"). The script then builds a prompt from an instruction file, the effect's code, a few numbers measured from the audio (loudness, brightness and similar, from `incontext/audio/dsp_feature.py`), and 5 worked examples.
   - **Output:** a JSON file of **6-band EQ settings** (low shelf, 4 bands, high shelf: gain in dB, frequency, and width) **or reverb settings**, plus the audio with those settings applied, using dasp-pytorch.
   - **The catch:** the audio it processes is hard-coded to `assets/{guitar|drums|piano}.wav`, and that `assets/` folder is **not even in the repo**. It does not take your song.
   - **Gating:** the Llama models are gated (`manual`; I checked with our token). **Mistral-7B-Instruct-v0.3 is not gated** (our token gets 307, which means it downloads).
   - **Size:** about 14.5 GB in bf16, which fits a 24 GB 4090 if it runs alone.
2. **`llm2fx-tools` (the 2026 "tool calling" paper).** This is training code only. **No trained weights are released, the dataset is "coming soon," and there is no inference script.** This half cannot run.
3. **Our wrapper `tools/run_llm2fx.py`** writes `needs_language_model` and exits 2 (lines 13-19). It produces nothing. Separately, `install_mix_llm2fx.sh` runs `pip install -e $CODE_ROOT/LLM2Fx`. The repo root has no `pyproject.toml`, so that fails silently (`|| true`).
4. **Can it be wired up? Yes, and cheaply.** Write about 60 lines that:
   - load Mistral-7B-Instruct-v0.3;
   - reuse `instruction_eq.txt`, `dsp_eq.py`, and the few-shot examples;
   - compute the same audio numbers **on your song** (or on one stem);
   - ask for EQ JSON;
   - apply it with `dasp_pytorch.parametric_eq`;
   - save `settings.json` plus the processed WAV.

   It can also be pointed at one of our listeners instead of a separate text model. The listeners are language models that also hear the song, so you could give them LLM2Fx's instruction and examples and ask for the same JSON. That's the most interesting version, but it means writing code per listener. The simplest working version is Mistral-7B on the mix pod.

   **Limits to know:** it only does EQ or reverb, one track at a time, starting from a describing word. It does not balance parts against each other. Its input is the kind of tone word you said you don't want to deal with. That's fine if a listener model writes the word instead of you.
   **Verdict: works after fix (new wrapper + Mistral-7B, ungated, 14.5 GB). Otherwise drop.**

### (b) FxNorm: does it mix or only normalize? Settled: it mixes, from 4 stems
Evidence: `github.com/sony/FxNorm-automix`, `automix/inference.py` lines 323-600.
- **Input:** four files, `--vocals --bass --drums --other`. It first "effect-normalizes" each stem, meaning it strips EQ, compression, reverb, and panning toward the average of the MUSDB18 training set. **Then a trained network mixes the four into one stereo WAV.** So MV Editor's "only normalizes" is wrong for the full model. It's only true for the `--baseline-sum True` mode, which just adds the normalized stems.
- **Output:** one mixed WAV. **No settings, no knob numbers.** You can listen to it, but it can't tell you what to set in Soundtrap.
- **Why ours produces nothing:**
  1. `run_fxnorm.py:34` calls `inference.py --input <song> --output <dir>`. Those options don't exist, so argparse errors out immediately. It also never passes the stems, the `--training-params` config, `--nets`, `--weights`, or `--features`.
  2. The repo's own `scripts/inference.sh` points at `trainings/results/ours_S_Lb/best_model_for_mixture_valid_stereo_loss_mean.params`. **That file is not in the repo**; only `current_model_for_mixture.params` is. Use that one, or `ours_S_pretrained`.
  3. The requirements pin `torch==1.9.0` and `setuptools==59.5.0` and need `soxbindings` and `aubio`. **None of those have Python 3.11 wheels** (I checked PyPI). So `install_mix_fxnorm.sh` fails silently (`|| true` everywhere), and the run dies at `import soxbindings` / `import automix`.
  4. `torch.load(args.nets)` (line 408) unpickles a whole saved model. On torch 2.6+ that fails unless the code is patched to `weights_only=False`.
  5. `librosa.resample(audio, SR, max_samplingrate, ...)` with positional arguments breaks on librosa 0.10+ when the song isn't 44.1/48 kHz.
  6. It races Demucs. On the mix-auto pod, Demucs and FxNorm are both "light" tools and start together (3 workers by default), so FxNorm looks for stems that don't exist yet (`run_fxnorm.py:23-27`).
- **Verdict: works after real fixes** (its own Python 3.9 venv with torch 1.13, or modern torch plus the `weights_only` and librosa patches, plus building soxbindings against `libsox-dev`; a new wrapper that passes Demucs stems and the correct weight file; run after Demucs). The output is a mix only. **It's from 2022 and was trained on MUSDB18 4-stem material.** Low priority. Keep it only if fixing it is cheap; I'd drop it from the first run.

### (c) StemFX, MEGAMI, Text2FX, dasp
**StemFX** (`github.com/barry-mir/stemfx`, `stemfx/api.py`). The weights are real (`barry-mir/stemfx-bsfilm`, not gated) and the package is on PyPI as `stemfx 0.2.0`.
- **It's a style-copy tool.** The only way to get a mix is `model.transfer_audio(song_a, song_b)`: it predicts a per-stem effects chain that makes song A sound like **song B**. **No mode works without a target song.** That conflicts with your no-reference rule.
- **Our wrapper is a fake success.** `run_stemfx.py:24` does `model(args.song) if callable(model) else None`, but the `StemFX` class has no `__call__` (api.py:80). So `result=None`, nothing is saved, it writes `{"saved": []}`, exits 0, and is marked **ok**.
- It also hard-codes 44100 when saving (line 35), but that never runs anyway.
- It's worth knowing it's the only tool that outputs **per-part effect settings** (`chain = {"vocals":[{"effect":..., "params":...}], ...}`).
- **Verdict: produces nothing. Drop it unless you allow a reference song.**

**MEGAMI** (`github.com/SonyResearch/MEGAMI`). The 3 release weights download fine (HTTP 200). It's real and it does mix: it takes a folder of separate parts and writes `MEGAMI_inference_sample{i}.wav`, **with no settings**. Problems:
1. **Two more checkpoints are needed and the manifest doesn't download them:** `music_audioset_epoch_15_esc_90.14.patched.pt` (LAION-CLAP music) and `fxenc_plusplus_default.pt` (FXEncoder++). The sources are up (HF 200), but the CLAP file has to be the "**patched**" version and the repo has no patch script. This is almost certainly the usual fix of deleting the `position_ids` key so newer transformers can load it. That part is my inference; I didn't verify it.
2. All paths are relative. The code expects `checkpoints/` and `conf/` in the folder it runs from, so it must `cd` into the MEGAMI folder first.
3. **The wrapper picks a random script.** `run_megami.py:26` takes the first `*infer*.py` from `rglob`, which could be `utils/laion_clap/training/infer_demo.py`, and passes `--input/--output` options that don't exist. The real entry point is the Python call in `run_inference.sh` (`Inference(...).run_inference_single_song(directory=<folder of stem WAVs>, num_samples=10)`).
4. **Install is impossible on Python 3.11.** The README says Python 3.13, and `requirements.txt` pins `audioop-lts==0.2.2`, which has no 3.11 build (I checked; pip finds none). So `uv pip install -r` fails as a whole, behind `|| true`, and nothing gets installed.
5. The default `num_samples=10` makes 10 mixes with 100 sampling steps each, which is slow. Use 2.
6. It's built for **unmixed** tracks at 44.1 kHz. We'd feed it Demucs stems pulled out of a finished mix, so expect separation artifacts.
- **Verdict: works after fix** (Python 3.13 venv, all 5 checkpoints, a correct wrapper, run after Demucs, `num_samples=2`). It gives mixed copies, **not settings**.

**Text2FX** (`github.com/anniejchu/text2fx`). This is real and works as wired. The CLI `python -m text2fx.apply <song> eq "<words>" --export_dir ...` writes `FXparams.json` (6-band EQ settings) and `output.wav`. msclap downloads its own weights (`microsoft/msclap`, not gated). Caveats:
- `core.preprocess_audio` **turns the song mono** and peak-normalizes it, so the output WAV is mono (core.py:543).
- Each optimization step only judges a **random 7-second slice** (msclap.py `audio_trim`), so the settings are a rough average.
- The prompts are hard-coded in `run_text2fx.py:8-12` ("warm", "clear and upfront", "less muddy, more present"). **No listener writes them**, which contradicts what you were told. The mix-text2fx pod has no listener on it.
- The `settings.json` the wrapper writes is just a description. The real numbers are in each `prompt_N/<text>/FXparams.json`.
- The official code targets Python 3.9; ours uses 3.11, so plan for one install failure.
- **Verdict: works as-is** (with these limits). For a fair comparison, also add `compression` to the chain, and later feed it prompts from a listener.

**dasp** (`dasp-pytorch`). This is an effects library, not a mixer. **Our wrapper is a fake success.** `run_dasp.py:28` calls `dasp_pytorch.gain(wav, torch.tensor([-1.0]))`, but the real signature is `gain(x, sample_rate, gain_db)`. That raises a TypeError, which gets caught, and the script **saves an unchanged copy of your song** as `dasp_default.wav` with status ok. Even if it worked, it's just "turn down 1 dB."
- **Verdict: produces nothing. Drop it as a tool.** It stays installed as a library that Text2FX and LLM2Fx use.

### (d) The five listeners
The common runner is `tools/listen_infer.py`. None of the five goes through a code path matching its model card.

| Listener | Does our code feed it audio? | Max audio (card) | What it really needs |
|---|---|---|---|
| **Music Flamingo** (`nvidia/music-flamingo-2601-hf`, not gated) | Probably not. `apply_chat_template` is right, but our code **doesn't cast `input_features` to bf16** (the card does: `inputs["input_features"].to(model.dtype)`). The resulting error is swallowed by a bare `except: pass` (lines 91-92), then it falls back to `processor(text=..., audio=...)`, which most likely fails. Also `batch_decode` isn't sliced, so the prompt gets copied into the report. | **20 min**, in 30-second windows (card) | `MusicFlamingoForConditionalGeneration` + `AutoProcessor`. **It's in stock transformers now** (I checked the 5.27.0 wheel: `models/musicflamingo/`). |
| **AF-Next** (`nvidia/audio-flamingo-next-hf`, not gated) | Same problem. Its config is **the same `MusicFlamingoForConditionalGeneration` class** (`model_type: musicflamingo`, transformers 5.6.0.dev0). | **30 min** (1800 s, card); mono 16 kHz | Same as MF. The card suggests a precise, explicit prompt. |
| **MOSS-Music** (`OpenMOSS-Team/MOSS-Music-8B-Instruct`, not gated; updated **Dec 3, 2026**) | **No.** `config.json` `auto_map` registers only AutoConfig and AutoProcessor, **not AutoModel or AutoModelForCausalLM**, so both loaders in lines 59-66 fail. Its processor also takes `audios=[...]` (not `audio=`) and needs `audio_input_mask` (repo `infer.py`). | Not published. It adds a time marker every 2 s, so long songs are expected; test with a full song. | `from src.modeling_moss_music import MossMusicModel` from the GitHub repo. Python 3.12 recommended, `torch==2.9.1+cu128` via `-e ".[torch-runtime]"`, ffmpeg 7, SGLang "strongly recommended." |
| **Step-Audio-2-mini** (not gated) | **No.** `AutoProcessor.from_pretrained` (line 55) fails because the repo has **no processor files** (file list checked). | Its own loader cuts audio into **25-second pieces** (`stepaudio2.py:73`) at about 12.5 tokens per second. The context is 16,384 tokens, so a 5-minute song (about 3,750 tokens) fits. | The `StepAudio2Base` class from `stepfun-ai/Step-Audio2` (`stepaudio2.py`), `transformers==4.49.0` (our venv pins this correctly). |
| **Step-Audio-R1.1** (not gated, 67 GB) | **No.** Same missing-processor failure. On top of that, `--prefer-vllm` is only set for voxtral (`run_bakeoff.py:131`), so R1.1 never even tries vLLM. And the vLLM branch, if it ran, **falls back to text only and still reports success** (lines 120-122). | 25-second pieces at 12.5 tokens/s; context **65,536** (config), so the whole song fits. | Image `stepfun2025/vllm:step-audio-2-v20250909` (I inspected it on Docker Hub: CUDA 12.8.1, Python 3.12, `NVIDIA_REQUIRE_CUDA=cuda>=12.8`, vLLM rebuilt from `stepfun-ai/vllm@step-audio2-mini`, ENTRYPOINT blank so a custom start command works). Run `vllm serve` with the card's chat template and `--interleave-mm-strings`; the client sends base64 WAV chunks and prefills `<think>`. Detail in MV Render Operator's B3. |

**Fix for all five (non-negotiable):**
- Delete the text-only fallback.
- Fail the run if the model's answer doesn't show it heard the audio. For example, ask it to state the song length and the first lyric line, then check those.
- Write one small loader per model, copying the card.
- Load each model once and loop over the songs (right now each song reloads the model).
- `max_new_tokens=800` is too small for R1.1, whose reasoning comes before the answer. Use about 8–12k tokens.

### (e) Splitters and measure tools
- **SAM-Audio:**
  - **Gated, and our token is refused:** `config.json` returns **403** for `sam-audio-large` **and** `sam-audio-small`; base is gated the same way. The judge model is gated too, while `pe-av-large` is not.
  - **The wrapper does nothing anyway.** `run_sam_audio.py` imports the package, writes a note, and exits 0, so it **saves no audio and still counts as ok**.
  - Install is fragile: 4 git dependencies (dacvae, ImageBind, a CLAP fork, the `perception_models@unpin-deps` branch) plus torchcodec, which needs FFmpeg libraries. There's no `|| true` in `install_split_sam.sh`, so **if SAM's install fails, `install_pod.sh` aborts and every venv after it on that pod never installs**: measure (Beat This!, loudness, librosa, band check), All-In-One, and SongFormer.
  - Fix: accept the license on HF, write the real call (`SAMAudio.from_pretrained` → `processor(audios=..., descriptions=["vocals","piano",...])` → `model.separate(...)` → save target and residual), and make install failures per-venv rather than fatal.
- **Karaoke model:** this one's a meaning problem, not a crash. `mel_band_roformer_karaoke_aufr33_viperx` splits **lead vocal vs. everything else**, and "everything else" includes the backing vocals. Run on the full song, as wired, you get "lead vocal" + "music with backing vocals," **not two vocal files**. Fix: run BS-RoFormer first, then run the karaoke model on its **vocals** file. That gives lead and backing separately.
- **BS-RoFormer, Mel-RoFormer, Demucs 4:** work. The release URLs return 200. Demucs saves its weights under `$TORCH_HOME/hub/checkpoints/`, not where the manifest downloads them, so it re-downloads 84 MB, which is harmless. Output sample rates come from each model (44.1 kHz), not your file. That's MV Editor's point 5, and it's real.
- **Beat This!:** **crashes.** `File2Beats(...)(path)` returns a **tuple (beats, downbeats)** (`beat_this/inference.py:301-309`, `postprocessor.py:83`). `run_beat_this.py:21` then does `float(x)` on each of the two arrays, which raises a TypeError. MV Editor's point 1 is confirmed. Fix: `beats, downbeats = model(path)` and save both. `dbn=True` needs madmom, which isn't installed in the `measure` venv; the git install works on 3.11 but `pip install madmom` doesn't. The checkpoint host (JKU Nextcloud) answers 200.
- **SongFormer:** **produces nothing.**
  - `run_songformer.py:19` takes the first `*infer*.py` from `rglob`, which could be `evaluation/eval_infer_results.py`. It passes `--input/--output/--model`, but the real `infer/infer.py` wants `-i <list file> -o <dir> --model SongFormer --checkpoint SongFormer.safetensors --config_path SongFormer.yaml -gn 1 -tn 1`, run from `src/SongFormer` with `PYTHONPATH=../third_party`.
  - Its weights must sit in `src/SongFormer/ckpts/` (via `utils/fetch_pretrained.py`, which our install only *prints* a reminder about), not in `$MODEL_ROOT/hf/...`. MuQ downloads from HF on first run.
  - `requirements.txt` pins `torch==2.4.0`, `numpy==1.25.0`, `msaf`, and `pesq`. If any of them fails to build, the whole `-r` silently fails.
  - Fix: a new wrapper plus fetch_pretrained at install time.
- **All-In-One:** **produces nothing.**
  - It imports `natten1dqkrpb/natten1dav` (`src/allin1/models/dinat.py:10`). NATTEN dropped those in 0.17.x and removed the rest in 0.20 ("dropped deprecated ops", per the NATTEN changelog and all-in-one issue #30 / PR #27, still unmerged). `pip install natten` gets 0.21.7, so the import fails.
  - Making it work needs NATTEN 0.17.5 (a matching prebuilt wheel or a long CUDA compile) **plus** the unmerged fork `govi218/all-in-one@gov/update-deprecated`.
  - It also runs its own Demucs.
  - `pipx "$VENV" allin1` has no `|| true`, so it can abort the pod's install.
  - **Verdict: drop.** Beat This! + SongFormer cover the same ground.
- **Band-energy check:** **produces nothing.** No `run_band_mask.py` exists in tools/, so the runner falls back to `run_command`, which points at `$CODE_ROOT/tools_wrapper/band_mask.py`. Nothing ever creates `tools_wrapper` (grep: it only appears in the dry-run CSV). Fix: rename to `tools/run_band_mask.py`, or point at `tools/band_mask.py`.
- **Loudness meter, librosa:** work. The loudness readings are thin (integrated loudness and sample peak only; no true peak, loudness range, curve, or per-stem numbers). MV Editor's point 4 is confirmed.
- **Essentia:** you said yes to adding it, but **it's not in any pod in `pods.json`**. `run_essentia.py` also assumes 44.1 kHz (line 20) and runs none of the tagging models that were the reason to add it. Fix: add it to split-measure with the mood/genre/instrument models, or don't claim it.
- **Lyric timing and a combined song map:** **nothing produces either** (MV Editor's points 2 and 3, confirmed). Add WhisperX (or similar) on the lead-vocal file, plus a merge script.

### (f) Pod plumbing
I confirm everything in MV Render Operator's B1/B2/S1:
- `launch_pods.py:189` uses `sleep infinity`, so nothing ever gets code or songs onto the pods.
- There's no terminate, deadline, or cap anywhere.
- All 8 pods write the same `results.csv` and rsync into the same folder.
- The pods can't reach the box.
- The Drive upload needs rclone, which pods don't have, so nothing uploads (`upload_gdrive.sh:26-56`).

New problems the earlier reviews missed:
1. **The results table lies.** `tools/checklist.py:24` marks a tool done if *any* file in its folder is non-empty. Every tool folder always gets `stdout.log` and `run_meta.json`, and most wrappers write `settings.json` even when they fail. So **every tool shows [x] whether or not it worked.** On top of that, there are the fake-success wrappers (SAM, StemFX, dasp, and the vLLM text-only path). Fix: each tool declares the files it must produce (for example, a mixer needs ≥1 WAV of at least 90% of the song's length plus a settings JSON), and anything missing is marked failed.
2. **One bad install can kill a whole pod.** `install_pod.sh:34` uses `check_call` with `set -e`, and several install lines have no `|| true` (sam-audio, allin1, stemfx). One failure stops all the installs after it.
3. **Python versions don't fit the tools.** Everything is built with 3.11 (`_common.sh:7`), but MEGAMI needs 3.13, MOSS prefers 3.12, FxNorm needs 3.8/3.9 (torch 1.9), and Text2FX targets 3.9. Each venv needs its own version.
4. **The order of tools on the mix pod is wrong.** The mixers need Demucs stems, but Demucs and the mixers are all "light" and run in parallel (`run_bakeoff.py:304, 317`). Fix: run the splitter as its own first step.
5. **Every pod clones all 24 code repos**, whatever `--only` says (`download_weights.py:249-251`). `Step-Audio-R1` alone is **1.8 GB** (I measured it in scratch). That's wasted minutes on 8 pods. Fix: clone only the repos that pod's tools use.
6. **The per-tool timeout is 20 minutes per song** (`run_bakeoff.py:268`). One hung listener on 4 songs is 80 minutes of billing. Fix: about 6 minutes per light tool and about 12 per listener, with a pod-level deadline above that.
7. **Card fallbacks have no price ceiling.** R1.1 has no `secure_fallback`, so the last resort in `pick_card` (lines 127-130) is **Secure PRO 6000 at about $2.69/hr**, picked silently.
8. **Song format.** Several tools read with soundfile, which can't open .m4a/AAC files. Convert all songs on the box to WAV first (48 kHz or 44.1 kHz, 24-bit), give them `s01..s04` IDs, and record a hash for each.
9. **Runtime downloads go to the wrong disk.** These tools download weights the first time they run: MuQ, msclap, Beat This!, stemfx's SCNet, SAM's T5 and PE-AV, plus allin1's own models. With no `HF_HOME` set, those land on the 20 GB container disk, not /workspace. Set `HF_HOME` and `TORCH_HOME` to /workspace, and pass `HF_TOKEN` to the pods (it's currently never passed).

### (g) The "two-minute Blackwell test": do you need a separate test pod?
**No. A separate test pod is pointless, and Taurean's instinct is right.** A test pod pays for the same boot and the same 12.8 GB image pull as the real pod. If it passes, the real pod pays for all of it again. What MV Render Operator actually described (its B4) is a check **inside the real R1.1 pod**, in its first minutes. That is the right design. Done properly:

1. As soon as the pod boots, **start the 67 GB model download in the background**, **and at the same time** run the hardware check. Downloading costs nothing extra; you pay for pod time either way.
2. The check takes about 1–2 minutes and needs no model files:
   - `nvidia-smi` (driver ≥ 570 for CUDA 12.8);
   - `python -c "import torch; print(torch.cuda.get_device_capability())"`, which should report `(12, 0)`;
   - a small matrix multiply on the GPU;
   - `python -c "import vllm, vllm._C"`;
   - optionally, a tiny open model (e.g. `facebook/opt-125m`, about 250 MB) through `vllm serve` for one request. That proves vLLM's compiled kernels run on sm_120, which is the real unknown, since StepFun rebuilt vLLM from source and the image doesn't record which chips it was built for.
3. **If any step fails:** kill the download, copy the log back, and **terminate the pod.** The total waste is boot + image pull + about 2 minutes, roughly 8–15 minutes at $1.69/hr, so **about $0.25–$0.45**. Then launch the fallback card.
4. **Even simpler option:** skip Blackwell for R1.1 entirely.
   - An **A100 80 GB** (Ampere, sm_80) is a chip StepFun's vLLM build almost certainly supports. The 67 GB of weights fit, leaving about 10 GB for working memory, which is tight. So use `--max-num-seqs 2` and `--max-model-len 24576`, run two songs at a time, and expect a bit more wall time. Community price is $1.19–1.39/hr, cheaper than the PRO 6000.
   - Or try vLLM's on-the-fly FP8 (`--quantization fp8`), which halves the weights to about 34 GB, on a 48 GB card. That's cheaper still, but it's my idea and nobody has tested it with StepFun's custom model. Treat it as an experiment, not the plan.

**Recommendation:** no separate test pod. Build the check into the first minute of the R1.1 pod, with the download running in parallel and automatic termination on failure. Prefer an A100 80 GB as the first choice unless you specifically want the extra headroom of the PRO 6000.

---

## Ranked failure list (most damaging first)

| # | Severity | Failure | Evidence | Fix |
|---|---|---|---|---|
| 1 | BLOCKER | Pods start idle, with no code, songs, run, copy-back, or shutdown, so you pay about $4.35/hr for nothing | `launch_pods.py:189`; no terminate anywhere | MV Render Operator B1/B2 (status server, in-pod deadline, terminate + verify) |
| 2 | BLOCKER | The results table can't be trusted: every tool shows done, and 4 code paths fake success | `checklist.py:24`; `run_sam_audio.py`, `run_stemfx.py:24`, `run_dasp.py:28`, `listen_infer.py:120-122` | Each tool lists the outputs it must produce; check them; remove the fallbacks |
| 3 | BLOCKER | **No listener actually hears the song** through the current loader (MOSS has no AutoModel; both Step models lack processor files; MF/AF-Next skip the bf16 cast and swallow the error) | `listen_infer.py:55-104`; HF configs and file lists | One loader per model, copied from its card; vLLM server for R1.1; a test that the model heard the audio |
| 4 | BLOCKER | The "settings" promise mostly fails: MEGAMI and FxNorm output no settings, StemFX needs a reference, dasp is a copy, LLM2Fx is a stub | upstream code (sections a–c) | Re-label them as "auto-mix copies (no settings)"; get settings from Text2FX + a wired LLM2Fx + the listeners |
| 5 | BLOCKER | The R1.1 image needs CUDA 12.8 (cu124 is planned); the PRO 6000 is unproven | `launch_pods.py:28-31`; Docker Hub config | StepFun image + `allowedCudaVersions`; first-minute in-pod check; A100 80 GB first choice |
| 6 | HIGH | Beat This! crashes on the tuple | `run_beat_this.py:21` vs `inference.py:301-309` | Unpack `(beats, downbeats)` and save both |
| 7 | HIGH | SongFormer, MEGAMI, FxNorm wrappers call made-up options and/or a randomly chosen script | `run_songformer.py:19-25`, `run_megami.py:26-44`, `run_fxnorm.py:34` | Write real wrappers (commands in sections b/c/e) |
| 8 | HIGH | Wrong Python versions mean MEGAMI and FxNorm never install (`audioop-lts`, `torch==1.9.0`, soxbindings and aubio have no 3.11 wheels); all failures silent | `install_mix_megami.sh`, `install_mix_fxnorm.sh`, PyPI checks | A Python version per venv; no `|| true` on the core package; per-venv failures don't stop the others |
| 9 | HIGH | SAM-Audio 403 plus a do-nothing wrapper; its install failure can stop the measure tools from installing | HF 403 on large and small; `install_pod.sh:34` | Accept the license or drop it; real wrapper; per-venv installs |
| 10 | HIGH | Mixers race Demucs on the mix pod | `run_bakeoff.py:304,317` | Run the splitter as its own first step |
| 11 | HIGH | All-In-One can't import current NATTEN | `dinat.py:10`; NATTEN changelog | Drop it |
| 12 | MEDIUM | Karaoke model on the full song doesn't give lead vs. backing vocals | model behavior; `manifest.json` karaoke run_command | Run it on BS-RoFormer's vocals file |
| 13 | MEDIUM | Band-energy check points at a folder that doesn't exist | `run_bakeoff.py:117-139`; `tools_wrapper` never created | Rename to `tools/run_band_mask.py` |
| 14 | MEDIUM | Text2FX prompts are hard-coded tone words, not written by a listener; output is mono | `run_text2fx.py:8-12`; `core.py:543` | Accept for this run, or do a second short pass with listener prompts; note it's mono |
| 15 | MEDIUM | Each pod clones 24 repos (the R1 repo is 1.8 GB) | `download_weights.py:249-251` | Clone only that pod's repos |
| 16 | MEDIUM | 20-minute timeout per tool per song; models reload every song | `run_bakeoff.py:268` | Shorter timeouts, pod deadline, load once |
| 17 | MEDIUM | Silent fallback to $2.69 Secure PRO 6000 | `launch_pods.py:127-130` | Price ceilings Taurean approves; otherwise refuse to launch |
| 18 | MEDIUM | No lyric timing, no combined song map, thin loudness, no Soundtrap-format settings, no loudness matching, Essentia missing | MV Editor 2–6; `pods.json` | Add WhisperX, a merge script, expanded loudness, one Soundtrap settings format, and loudness-match the mixes before listening |
| 19 | LOW | HF token and HF cache not set on pods; first-run downloads fill the 20 GB container disk | `launch_pods.py:190-199` | Set `HF_TOKEN`, `HF_HOME`, `TORCH_HOME` to /workspace |
| 20 | LOW | Song formats and name collisions | `run_bakeoff.py:35-36` | Convert to WAV on the box; `s01..s04` IDs + hashes |

---

## Per-tool verdict

| Tool | Verdict |
|---|---|
| BS-RoFormer | **Works as-is** |
| Mel-RoFormer | **Works as-is** |
| Demucs 4 | **Works as-is** (outputs 44.1 kHz; add a length/sample-rate check) |
| Karaoke | **Works after fix:** run it on BS-RoFormer's vocals file, or you don't get lead vs. backing vocals |
| SAM-Audio | **Produces nothing.** Works after: accepting the HF license (403 today) + a real wrapper + its own install not stopping the others. Otherwise drop |
| SongFormer | **Produces nothing.** Works after: a new wrapper (correct `infer.py` options, run from `src/SongFormer`, `fetch_pretrained.py`) |
| Beat This! | **Crashes.** Works after a 2-line fix (unpack the tuple, save downbeats) |
| All-In-One | **Produces nothing. Drop** (NATTEN API removed; needs an unmerged fork plus old NATTEN) |
| Loudness meter | **Works as-is** (thin; expand to true peak, loudness range, curve, per-stem) |
| librosa | **Works as-is** |
| Band-energy check | **Produces nothing.** Works after renaming/pointing the script |
| Essentia | **Not in the plan yet.** Add with the tagging models if you want it |
| Text2FX | **Works as-is** (mono output; tone-word prompts; settings in `FXparams.json`) |
| dasp | **Produces nothing (copies your song). Drop as a tool** |
| StemFX | **Produces nothing; needs a reference song. Drop** (unless you allow a reference) |
| MEGAMI | **Produces nothing.** Works after: Python 3.13 venv, 5 checkpoints (2 missing), real wrapper, after Demucs. Mixes only, no settings |
| FxNorm | **Produces nothing.** Works after: an old-torch venv or patches, soxbindings build, real wrapper with stems and the right weight file. Mix only, no settings. **Low priority; I'd drop it from run 1** |
| LLM2Fx | **Produces nothing (stub).** Works after: a 60-line wrapper using **Mistral-7B-Instruct-v0.3** (ungated, ~14.5 GB) to output EQ settings for your song. The 2026 "Tools" half has no weights: can't run |
| Music Flamingo | **Likely fails.** Works after: a card-exact loader (bf16 cast, slice the output) |
| AF-Next | **Likely fails.** Works after: same loader as MF (same model class) |
| MOSS-Music | **Fails.** Works after: a loader using the repo's `MossMusicModel` + `audios=` + `audio_input_mask`; Python 3.12, cu128 |
| Step-Audio-2-mini | **Fails.** Works after: using the Step-Audio2 repo's `StepAudio2Base` (it chunks into 25-second pieces itself) |
| Step-Audio-R1.1 | **Fails.** Works after: StepFun vLLM image + `vllm serve` + an in-pod client with 25-second chunks and `<think>` prefill, no text-only fallback; CUDA 12.8 card; first-minute self-check |

---

## What a run that actually works would look like (my suggestion; costs $0 to prepare)

1. Fix the plumbing (MV Render Operator B1/B2), the output checks (#2), and the listener loaders (#3) **before anything else.**
2. **Merge the two mix pods into one 4090 pod.** dasp and StemFX are gone. Order: Demucs → MEGAMI → Text2FX → LLM2Fx (Mistral-7B) → FxNorm only if it's fixed. Saves one pod.
3. **Music Flamingo and AF-Next can share one 48 GB pod.** It's the same model class and venv, loaded one after the other. Saves another boot and install. Optional.
4. **R1.1:** A100 80 GB first, PRO 6000 as the second choice, both with the first-minute self-check and the download running in parallel.
5. **Smoke test inside every pod:** run a 30-second clip through each tool right after install, before the real songs. If a tool fails, mark it failed and move on rather than burning 20 minutes per song.
6. Before anyone listens: loudness-match every mixed copy, and convert every "settings" output to one Soundtrap-shaped format (volume dB, pan, low/mid/high EQ, compressor threshold and ratio).
7. Only after a $0 dry run reads clean, ask Taurean for the go, with the exact pod list, ceiling prices, and the total cap.

Sources checked: GitHub clones of SonyResearch/LLM2Fx, sony/FxNorm-automix, SonyResearch/MEGAMI, barry-mir/stemfx, anniejchu/text2fx, csteinmetz1/dasp-pytorch, CPJKU/beat_this, ASLP-lab/SongFormer, facebookresearch/sam-audio, mir-aidj/all-in-one, stepfun-ai/Step-Audio2, OpenMOSS/MOSS-Music, stepfun-ai/Step-Audio-R1. HF model cards, configs, and file lists for all five listeners and SAM-Audio (with the box token). PyPI wheel checks (audioop-lts, soxbindings, aubio, torch 1.9.0, stemfx, multiafx, natten, transformers 5.27.0). Docker Hub image config for `stepfun2025/vllm:step-audio-2-v20250909`. NATTEN changelog and all-in-one issue #30 / PR #27.
