# Details and nitpicks review of the RunPod audio bake-off

Reviewer: details/nitpicks sub-agent. Date: Wed Dec 9, 2026, about 2:20 to 2:40 PM ET.
Read-only. Nothing launched, no RunPod create call made, no plan file edited. This file is the only thing written to the plan folder.
My scratch work is in `/tmp/nit_*` (a copy of the folder at `/tmp/nit_copy`, shallow clones of the upstream repos in `/tmp/nit_upstream`, a test tone song with a space in its name, and a small CPU venv).

## What I checked and how

- `bash -n` on all 35 `.sh` files: all pass. `python -m py_compile` on `run_bakeoff.py`, `data_root.py`, `pods/launch_pods.py`, `scripts/*.py`, `tools/*.py`: all pass. `manifest.json`, `pods/pods.json`, `pods/pods.yaml` parse. **`manifest.yaml` does not parse** (item 33).
- Ran locally on CPU with a 20 s, 48 kHz, 24-bit stereo test tone: `launch_pods.py` (plan only, plus a fake live catalog for every pod), `run_bakeoff.py --dry-run`, a real `run_bakeoff.py` run of pyloudnorm, librosa, band-mask, beat-this, checklist and bounce, the wrappers for pyloudnorm, librosa, band-mask, essentia, SAM-Audio (stub package), Beat This! (stub), StemFX (stub), `download_weights.py --dry-run`, and `install/_common.sh` with a fake uv installer.
- Cloned (shallow, source only, no weights) and read the upstream repos: Beat This!, dasp-pytorch, Text2FX, StemFX, MEGAMI, FxNorm-automix, SongFormer, SAM-Audio, MOSS-Music, LLM2Fx. Read the HF model cards and file lists for Music Flamingo, AF-Next and MOSS-Music. Checked PyPI metadata for audio-separator, demucs, msclap, stemfx, multiafx, audioop-lts, essentia, huggingface_hub.
- Read `REVIEW_mv-render-operator.md` in full. `REVIEW_adversarial.md` appeared while I was finishing; I skimmed it afterward. It independently found the same problems with Beat This! (item 6), StemFX (10), dasp (11), band-mask (5), MEGAMI's missing checkpoints and Python 3.13 pin (4, 8), the mix-pod ordering race (19), the honest-checklist problem (17) and the 24-repo clone. Those items are kept here because I give the exact lines and fixes and tested several of them. **Items only in this file, as far as I can tell:** 1, 2, 3, 7 (SongFormer flags and missing MusicFM files), 12 (SAM-Audio stub and API), 13 (Text2FX output is mono, 44.1 kHz, peak-normalized), 14 (listener loaders, dtype cast, MOSS auto_map), 15, 16 (input symlinks everywhere), 20, 21 (audio-separator FLAC/44.1 kHz/0.9-normalization defaults), 25, 26, 27, 28, 29, 30, 31, 33, 36, 37 and section F (Essentia).
- **Not repeated here (MV Render Operator already has them):** idle `sleep infinity` pods and no copy-back; no terminate, deadline or cap; R1.1 vLLM path and silent text-only fallback; cu124 vs Blackwell; SAM-Audio gate and HF token never reaching pods; fallback price ceilings; the "any one file means skip" check in `download_weights.py:86-92,119`; cloning all repos on every pod (`download_weights.py:249-251`); `HF_HOME` and the 20 GB container disk; `--light-workers 1` on 24 GB cards; models reloading per song; all 8 pods writing to one results.csv; song set and 80-character name collisions; docs saying nine pods and Voxtral; dropping All-In-One and LLM2Fx.

Confidence markers: **[ran]** I reproduced it locally. **[read]** I read it in the upstream source or model card. **[infer]** reasoning only, not run.

---

# A. Things that stop a pod from running at all

### 1. `install/_common.sh:13-31`: on a fresh pod every install script dies with `uv: command not found` [ran]
- `need_uv` installs uv to `~/.local/bin` and does `export PATH` (line 17), but it is called from inside `make_venv`, which every install script runs as `VENV="$(make_venv "$NAME")"`. A `$(...)` is a subshell, so the PATH change is lost. The next line in the script calls `pipx` (line 33-36) which runs `uv pip install`, and the parent shell still cannot find `uv`.
- Same call, second bug: `echo "Installing uv..."` and the installer's stdout go into the `$(...)`, so `$VENV` becomes `Installing uv...\n<installer text>\n/workspace/venvs/split`. I reproduced this with a fake installer: `VENV=[Installing uv... / uv installed / /tmp/nit_data/venvs/foo]`, then `./_common.sh: line 35: uv: command not found`, exit 127.
- This only bites if the pod image has no uv. I could not confirm whether `runpod/pytorch:2.4.0-py3.11-cuda12.4.1-devel-ubuntu22.04` ships uv; I believe not. Check it before launch.
- Fix (any one of these):
  ```bash
  # _common.sh: put at the top level, not inside make_venv
  need_uv() {
    command -v uv >/dev/null 2>&1 && return 0
    echo "Installing uv..." >&2
    curl -LsSf https://astral.sh/uv/install.sh | sh >&2
  }
  export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
  need_uv
  make_venv() { ...; uv python install "$PYTHON_VERSION" >&2 || true; uv venv --python "$PYTHON_VERSION" "$dir" >&2; echo "$dir"; }
  ```
  or simply `python3 -m pip install -q uv` as the first line of the pod boot script (pip is in the image).

### 2. `scripts/download_weights.py:57-59`: the download step also needs uv before install has run [read]
- `ensure_hf_cli` exits with "Need uv on PATH to bootstrap the hf CLI" when there is no `hf` and no `uv`. The pod plan runs download first (and R1.1 wants download and install in parallel), so on a fresh pod the download dies on its first line.
- Fix: boot script runs `python3 -m pip install -q uv huggingface_hub` once. Then `hf` and `uv` both exist and `ensure_hf_cli` returns at line 47.
- Related: `huggingface_hub` is now 2.6.0 on PyPI and has no `cli` or `hf_transfer` extras (its extras are oauth, torch, fastai, hf-xet, mcp...). Line 54 and 64-65 ask for `huggingface_hub[hf_transfer,cli]`. uv warns about unknown extras rather than failing, as far as I know, but I did not run it [infer]. Use plain `huggingface_hub`; `HF_HUB_ENABLE_HF_TRANSFER` (line 132, `download_weights.sh:8`) does nothing in 2.x.

### 3. `install/install_*.sh`: the code-dir checks make installs silently do nothing, and they race the download [read]
- `install_mix_megami.sh:12-15`, `install_mix_fxnorm.sh:14-16`, `install_mix_llm2fx.sh:12-15`, `install_measure_songformer.sh:12-20`, `install_listen_step_r1.sh:13-18`, `install_listen_step2.sh:14-19`, `install_listen_moss.sh:13-18` all do `if [[ -d "$CODE_ROOT/<repo>" ]]` with no `else`. If the clone is missing or not finished yet, they install torch only and print `DONE`. Plan `download_weights.py` cloned repos and `install_pod.sh` are meant to overlap, so this is a real race.
- `-e ... || true` (for example `install_measure_songformer.sh:14,16`, `install_mix_megami.sh:13`) turns a failed install into success.
- Fix: in each script, `[[ -d "$CODE_ROOT/X" ]] || { echo "ERROR: $CODE_ROOT/X missing (download not finished)"; exit 1; }`, and delete the `|| true` on the lines that matter. Have `install_pod.sh` wait for `$CODE_ROOT/<repo>/.git` before starting that venv.

### 4. `install/install_mix_megami.sh:14`: MEGAMI's `requirements.txt` cannot install on Python 3.11, and the failure is swallowed [read]
- MEGAMI's `requirements.txt` is a frozen Python 3.13 environment: `audioop-lts==0.2.2` (PyPI says `requires_python >=3.13`), `numpy==2.2.6`, `torch==2.7.0`, `torchaudio==2.7.0`, `transformers==4.55.0`, `huggingface-hub==0.34.4`, `demucs==4.0.1`, CUDA 12.6 libs. The README says `conda create -n automix python=3.13`.
- The shared `_common.sh` makes a Python 3.11 venv with cu124 torch, so `-r requirements.txt` fails to resolve; `|| true` hides it. MEGAMI would then fail at import.
- Fix: in `install_mix_megami.sh` put `export PYTHON_VERSION=3.13` before `make_venv`, skip `install_torch`, and run `pipx "$VENV" -r "$CODE_ROOT/MEGAMI/requirements.txt"` without `|| true`.

### 5. `tools/band_mask.py` and `run_bakeoff.py:117-122`: band-mask always fails [ran]
- The runner only uses a wrapper named `tools/run_<id with _>.py`. For `band-mask` that is `run_band_mask.py`, which does not exist (the file is `band_mask.py`). So it falls back to the manifest `run_command`, `"$VENV/bin/python" "$CODE_ROOT/tools_wrapper/band_mask.py"`. Nothing ever creates `$CODE_ROOT/tools_wrapper/` on a pod. The real run gave `band-mask: fail:2`.
- Even if renamed, the wrapper command passes `--model-root` and `--code-root`; `band_mask.py:78-82` does not accept them. I ran it: `error: unrecognized arguments`.
- Fix: `git mv tools/band_mask.py tools/run_band_mask.py` (or add a 10-line `run_band_mask.py`), and add `ap.add_argument("--model-root", default=""); ap.add_argument("--code-root", default="")` after line 80. Also correct the manifest `run_command` to `"$VENV/bin/python" "$CODE_ROOT/../audio-bakeoff/tools/..."`, or delete the dead `tools_wrapper` paths: 19 tools in `manifest.json` still point at `$CODE_ROOT/tools_wrapper/*.py`, which does not exist anywhere.

### 6. `tools/run_beat_this.py:18-23`: crashes on every song [read + ran against a stub with the real return shape]
- `File2Beats.__call__` returns `(beats, downbeats)`, two numpy arrays (`beat_this/inference.py`, `Audio2Beats.__call__` returns `self.frames2beats(...)`, and the Postprocessor docstring says it returns beat and downbeat tensors). The wrapper treats the result as one array. `hasattr(tuple, "tolist")` is false, so it does `list(beats)`, then `float(<array>)` and raises `TypeError: only 0-dimensional arrays can be converted to Python scalars`.
- Also `device="cuda"` is hard-coded (line 18), so it dies on a CPU test, and only beats are written (no downbeats, which MV Editor also flagged).
- Fix:
  ```python
  import torch
  dev = "cuda" if torch.cuda.is_available() else "cpu"
  beats, downbeats = File2Beats(checkpoint_path="final0", device=dev, dbn=False)(args.song)
  (out/"beats.json").write_text(json.dumps({"beats_seconds":[float(x) for x in beats],
        "downbeats_seconds":[float(x) for x in downbeats]}, indent=2))
  ```
  Write a tab-separated `beats.tsv` too (time and beat number is what the upstream CLI writes). `dbn=True` needs `madmom`, which the `measure` venv does not install, so leave it off.

### 7. `tools/run_songformer.py:14-26`: wrong script and wrong flags [read]
- Real entry point: `src/SongFormer/infer/infer.py`, run from `src/SongFormer/` with `PYTHONPATH=../third_party`, flags `-i <list.scp>` (a text file with one audio path per line, not an audio file), `-o <out_dir>`, `--model SongFormer`, `--checkpoint SongFormer.safetensors`, `--config_path SongFormer.yaml`, `-gn 1 -tn 1` (see `src/SongFormer/infer.sh`). Output is `<out_dir>/<song stem>.json`.
- The wrapper picks the first file matching `*infer*.py` or `*demo*.py` anywhere under the repo, so it can pick any file, and passes `--input`, `--output`, `--model <weights dir>`. argparse accepts `--input`/`--output` as abbreviations of `--input_path`/`--output_path`, which hides the mistake, but `-i` would still be an audio file, `--model` would be a directory path, and `--checkpoint` and `--config_path` are missing.
- It also needs files nobody downloads: `ckpts/SongFormer.safetensors` and `ckpts/MusicFM/{msd_stats.json,pretrained_msd.pt}` inside `src/SongFormer/`, produced by `python utils/fetch_pretrained.py` (the MusicFM files come from the separate HF repo `minzwon/MusicFM`, which is not in `manifest.json`). `install_measure_songformer.sh:17-19` only prints a reminder.
- Fix: in the wrapper `cd` into `$CODE_ROOT/SongFormer/src/SongFormer`, write `songs.scp`, run `fetch_pretrained.py` if `ckpts/SongFormer.safetensors` is missing, and run
  `python infer/infer.py -i songs.scp -o <out> --model SongFormer --checkpoint SongFormer.safetensors --config_path SongFormer.yaml -gn 1 -tn 1` with `PYTHONPATH=../third_party:$PYTHONPATH`. Check that `<out>/<stem>.json` exists, else `sys.exit(1)`.
- Note `get_processed_ids` skips any `<stem>.json` already in the output dir, and the wrapper writes `settings.json` there first (line 16), so a song named "settings" would be skipped. Write settings elsewhere.

### 8. `tools/run_megami.py:17-45`: wrong entry point, wrong flags, missing checkpoints [read]
- There is no `inference.py`, `scripts/inference.py` or `infer.py` at the top of the repo. The real code is `inference/inference.py` (a class `Inference`, no `__main__`) driven by `run_inference.sh`, which takes `path_dry_tracks=<dir>` and calls `Inference(method_args).run_inference_single_song(directory=..., num_samples=10, exp_name="public")`. The `rglob("*infer*.py")` fallback will find `inference/inference.py`; running that as a script defines a class and exits 0, or fails on its imports. Either way no audio.
- `--input/--output/--fxgenerator/--fxprocessor/--clap` do not exist anywhere in MEGAMI.
- Inference reads a **directory of dry stem `.wav` files at 44.1 kHz** (`glob(directory/*.wav)`, longer than `load_segment_length`) and writes `<directory>/public/MEGAMI_inference_sample<i>.wav` **into the input directory**, 44.1 kHz, `num_samples` outputs. With `num_samples=10` that is ten diffusion runs of T=100 per song; set it to 1-2.
- Checkpoints must be in `checkpoints/` relative to the working directory: `FxGenerator_public.pt`, `FxProcessor_public.pt`, `CLAP_DA_public-100000.pt` (the config says `-100000`; the release and `manifest.json` call it `CLAP_DA_public.pt`, so rename or symlink), `music_audioset_epoch_15_esc_90.14.patched.pt` (LAION-CLAP music checkpoint, "patched"), and `fxenc_plusplus_default.pt` (HF `yytung/fxencoder-plusplus`). **The manifest only downloads the first three** (`manifest.json` megami weights, 1.437 GB). The last two are missing, so inference fails at model load. I could not tell how the "patched" LAION file is produced; ask the MEGAMI authors or check their issues before launch.
- Fix: write a real wrapper: copy the Demucs stems into `<tmp>/stems/` as 44.1 kHz WAV, symlink the five files into `$CODE_ROOT/MEGAMI/checkpoints/`, run the `run_inference.sh` Python block with `cwd=$CODE_ROOT/MEGAMI`, `num_samples=1`, then copy `<tmp>/stems/public/*.wav` into `$OUT`. Exit 1 if no wav was produced.

### 9. `tools/run_fxnorm.py:15-38`: wrong flags, so it exits with an argparse error [read]
- Upstream `automix/inference.py` takes `--vocals --bass --drums --other --output` (required) `--features` (required) plus `--training-params --nets --weights`. The wrapper's `--input/--output` flags do not exist, so it fails with an argparse error (rc 2) even though its own line 31 says "Do not invent flags".
- **Correction to my first draft:** the impulse-response folders are optional (`default=None`; without them the code just removes `reverb` and `prereverb` from the effect list, `inference.py:375-376,540-558`). So FxNorm is not blocked by missing IRs. `REVIEW_adversarial.md` section (b) has the full list of what else is needed (`--training-params configs/ISMIR/ours_S_Lb.py` etc., weights file name, `weights_only`, soxbindings and aubio wheels). I agree with it.
- Extra detail not in the other reviews: `scripts/inference.sh` sets `export CUDA_VISIBLE_DEVICES=1`, which would hide the only GPU on a one-GPU pod if anyone runs that script as is. The repo ships `trainings/results/ours_S_pretrained/{current_model_for_mixture.params,net_mixture.dump}` but not the `best_model_for_mixture_valid_stereo_loss_mean.params` the script names.
- The pinned `torch==1.9.0`, `setuptools==59.5.0` cannot share the cu124 py3.11 torch 2.6 venv; needs its own old-Python venv.

### 10. `tools/run_stemfx.py:14-38` plus `pods.json` mix-auto: StemFX cannot mix a single song [read + ran against a stub]
- In the real `stemfx` package, `stemfx.load()` returns an object (`stemfx.api.StemFX`) with `embed()`, `transfer(emb_orig, emb_target)` and `transfer_audio(orig, target)`. It has **no `__call__`** (I grepped `api.py`), so `model(args.song)` is skipped by the `callable(model)` check, `result` is `None`, nothing is saved, and the script prints `stemfx finished []` and exits **0**. I ran the wrapper against a stub with the same shape: rc 0, `"saved": []`. The runner reports `status=ok`.
- More important: StemFX is a **style-transfer** model. `transfer_audio` needs a second song as the target. That is a reference track, which Taurean ruled out. It also crops everything to 10 s (`_to_stems`, `_ensure_segment`) and loudness-normalizes to -23 LUFS, so even with a reference the output is a 10 s clip at a different loudness.
- Fix: drop StemFX from the mix-auto pod, or keep it only as "embedding" and report it as not a mixer. Never exit 0 with an empty `saved`.

### 11. `tools/run_dasp.py:23-32`: the "mix" is a copy of the input, reported as ok [read]
- Real signature: `dasp_pytorch.gain(x, sample_rate, gain_db)`. The wrapper calls `dasp_pytorch.gain(wav.unsqueeze(0), torch.tensor([gain_db]))`. That raises `TypeError` (missing `gain_db`), `except Exception` catches it, and `settings["applied"] = "passthrough (...)"`. `dasp_default.wav` is then an unchanged copy of the song and the run is `ok`.
- Even with the call fixed, a -1 dB gain is not a mixer. dasp-pytorch is a library of effect blocks (gain, parametric_eq, compressor, stereo_widener, ...), so as a "tool" it only makes sense as the engine behind Text2FX or a fixed chain.
- Fix: replace with `dasp_pytorch.gain(x, sr, torch.tensor([gain_db]))`, and remove the broad `except` so a failure is a failure; or drop `dasp` from `mix-text2fx` and keep it purely as Text2FX's dependency.

### 12. `tools/run_sam_audio.py:14-31`: a stub that prints success [ran against a stub package]
- It imports the package, writes `settings.json`, prints "inspect official inference API on the pod", and exits 0. It never separates anything. I ran it: rc 0 and the only file is `settings.json`.
- Real API (SAM-Audio README):
  ```python
  from sam_audio import SAMAudio, SAMAudioProcessor
  model = SAMAudio.from_pretrained("facebook/sam-audio-large"); proc = SAMAudioProcessor.from_pretrained(...)
  batch = proc(audios=[song], descriptions=["vocals"]).to("cuda")
  with torch.inference_mode(): r = model.separate(batch, predict_spans=False, reranking_candidates=1)
  torchaudio.save("target.wav", r.target.cpu(), proc.audio_sampling_rate); torchaudio.save("residual.wav", r.residual.cpu(), proc.audio_sampling_rate)
  ```
  One call per text prompt; the prompts have to be lowercase noun phrases ("lead vocals", "bass guitar", "kick drum").
- `from_pretrained` takes the HF id, not the local dir the downloader fills. Pass `$MODEL_ROOT/hf/facebook/sam-audio-large` if it has the needed files, otherwise set `HF_HOME` on the volume. SAM-Audio also pulls `facebook/pe-av-large` and more at load time (not in the manifest or the download size).
- Dependencies: `pyproject.toml` needs `torchcodec`, `imagebind`, `laion-clap` from git, `perception-models@unpin-deps`, `transformers>=4.54`. Installing `torchcodec` after the cu124 torch 2.6 will likely pull a different torch. Run `uv pip check` and `python -c "import torch;print(torch.__version__)"` after the install.
- A four-minute song at once may not fit. Chunk the song (for example 30 s with overlap) and loop the prompts.

### 13. `tools/run_text2fx.py` and the whole "prompt" idea [read]
- `PROMPTS = ["warm", "clear and upfront", "less muddy, more present"]` (lines 8-12): those are exactly the "describe the sound in words like warmer" prompts Taurean ruled out. `manifest.json` `run_command` uses `"warm, clear, upfront"`. The plan told Taurean "a listening model writes the instruction, so you never have to"; the wrapper does not read any listener output. Pick one: wire in the listener text, or label this honestly as "fixed example phrases".
- `text2fx.apply` preprocesses with `preprocess_audio`: `sig.to_mono().resample(44_100).ensure_max_of_audio()` (`core.py:543`). The exported `output.wav` is **mono, 44.1 kHz and peak-normalized** to full scale, and `input_to_text2fx.wav` is the same. It is not your song's channels, rate or loudness, so it cannot be dropped into Soundtrap or compared by loudness. CLAP also hears a random 7 s crop of the song (`msclap.py` `audio_trim`), so the EQ is tuned to that crop only.
- Output layout: `<export_dir>/<YYYY-MM-DD>/<slug of prompt>/output.wav` plus `FXparams.json`. That is nested two levels below `prompt_N/`. Fine for `rglob`, annoying for people.
- Time: 3 prompts x 600 steps through CLAP on the whole song per song. Unmeasured. The runner's default `TOOL_TIMEOUT` is 1200 s (`run_bakeoff.py:268`) per tool per song; if it times out it kills all three prompts (rc 124, status `timeout`). Smoke-test one song and set `--timeout`, or cut the song to a 30 s excerpt for this tool.
- `msclap.CLAP(version='2023', use_cuda=True)` downloads its own weights into its own cache at first use. The `CLAP_weights_2023.pth` that the downloader fetches (`manifest.json` text2fx, 0.69 GB) is never used. Harmless but wasted.
- `install_mix_text2fx.sh:17`: `|| true` hides a failed Text2FX install (this is the only place Text2FX is installed when `$CODE_ROOT/text2fx` is missing). `msclap` pins `numpy<2`, `librosa<0.11`, `transformers<5` while `install_torch` just put numpy 2 and librosa 0.11 in; uv will re-resolve, but run `uv pip check`.

### 14. `tools/listen_infer.py:59-104`: the generic loader likely fails on three of the four mid-size listeners, and hides why [read]
- **Music Flamingo / AF-Next:** HF `config.json` says `MusicFlamingoForConditionalGeneration` (model type `musicflamingo`). The model cards load it with `from transformers import MusicFlamingoForConditionalGeneration, AutoProcessor` (Music Flamingo card) and `AutoModel` (AF-Next card), and they **cast `inputs["input_features"]` to `model.dtype`** (bf16) before `generate`, then decode only `outputs[:, inputs.input_ids.shape[1]:]`. The wrapper tries `AutoModelForCausalLM` first (not registered for that model type), then `AutoModel`. After `apply_chat_template` it moves tensors to the device but never casts `input_features` to bf16, so `generate` raises a dtype error. Line 91-92 is `except Exception: pass`, which discards that error. The second path (lines 94-104) uses `processor(text=..., audio=..., sampling_rate=...)`, which these processors do not take. And line 89 decodes the whole sequence including the prompt, so even a success contains the prompt text in `report.txt`. The cards say to `pip install --upgrade transformers` (Music Flamingo card says "from our fork, awaiting merge"). `install_listen_nvidia.sh:12` says `transformers>=4.51`; after install, run `python -c "from transformers import MusicFlamingoForConditionalGeneration"` as a gate.
- **MOSS-Music:** `config.json` `auto_map` only has `AutoConfig` and `AutoProcessor`, **no `AutoModel` entry**, and the class is `MossMusicModel`. Both `AutoModelForCausalLM` and `AutoModel` will fail. The official `infer.py` in the MOSS-Music repo does `from src.modeling_moss_music import MossMusicModel`, `processor(text=prompt, audios=[raw_audio], return_tensors="pt")` (note `audios`, plural), sets `inputs["audio_input_mask"] = inputs["input_ids"] == processor.audio_token_id`, casts `audio_data` to the model dtype, and uses `enable_time_marker=True`. None of that is in `listen_infer.py`. It also needs the repo's pinned stack (`torch==2.9.1+cu128`, `transformers==4.57.1`, `torchcodec==0.9.*`, MV item B4).
- Line 55 `AutoProcessor.from_pretrained(...)` is outside any try, so a processor failure raises before the `errors` list is built; the traceback is lost and no `report.txt` is written (the failure goes to the log only).
- Fix: write one small loader per tool (as in each model card), remove the bare `except: pass`, and make every failure append its traceback to `errors`. Cast `input_features` to `model.dtype`. Decode only the generated tokens.

---

# B. The runner reports success when nothing was produced

### 15. `run_bakeoff.py:238`: `status = "ok"` whenever the exit code is 0 [ran]
- `status` ignores whether any output exists. Combined with items 10-12 this means SAM-Audio, StemFX and dasp all show `ok`. `output_paths` is never empty either, because it always lists the input symlink (item 16).
- Fix after line 237:
  ```python
  produced = [p for p in out_dir.rglob("*") if p.is_file() and "input_copy" not in p.parts
              and p.name not in {"stdout.log","run_meta.json","settings.json"} and p.stat().st_size > 0]
  row["status"] = ("ok" if produced else "fail:no_output") if rc == 0 else ("timeout" if rc == 124 else f"fail:{rc}")
  ```
- `main()` also always returns 0 (line 352), even if every tool failed. Return 1 when any row is not ok/skipped so a wrapper script can notice.

### 16. `run_bakeoff.py:199-210`: every tool folder gets a symlink to the input song [ran]
- `input_copy/<song>` is created inside each tool's output folder. Consequences I saw in the real run: `output_paths` lists the input as an output; `bounce.py:21-28` copies the original song into every tool's slot (`bounce/<tool>/tone song.wav`, 28 MB for one 5.7 MB song and six tools); `fxnorm` (item 20) counts it as a stem; `rsync -a` (`sync_off_pod.sh:39`) copies the symlinks as symlinks that point at `/workspace/...` on the pod, dangling on the box.
- Fix: only create `input_copy` for tools whose `run_command` uses `$SONG_DIR` (just `scnet`, which is dropped), or put it in a hidden `<song>/_input/` folder once. Also skip it in `list_outputs` and `bounce.py`.

### 17. `tools/checklist.py:24`: every tool shows `[x]`, including failed ones [ran]
- `done` is "any non-empty file in the tool dir". `stdout.log` always has at least the `$ cmd` line, so in my run `band-mask` and `beat-this` (both failed) were `[x]`.
- Fix: read `run_meta.json` and set `done = meta["rc"] == 0` and at least one output file that is not a log, meta or input; better, read `status` from the row in `results.csv`.

### 18. `tools/run_llm2fx.py:13-19` is a deliberate `exit(2)`, but `manifest.json` still says `bakeoff_include: true` [read]
- Facts about the real repo (SonyResearch/LLM2Fx), since Taurean asked what "probably needs an extra AI model" means: the repo has two projects. **LLM2Fx** (`llm2fx-1/`) takes only text: `run_llm.py --model_name mistral_7b --eq_type reverb --timbre_word church --inst_type guitar` and prints EQ or reverb parameters as JSON from a local LLM (`llama3_1b/3b/8b`, `mistral_7b`, downloaded from HF at run time). It never reads the song. **LLM2Fx-Tools** (`llm2fx-tools/`) takes a dry and a wet audio pair (a before/after, which is a kind of reference), and the repo is training code only: no weights and "Dataset (coming soon)". Neither takes one song and mixes it.
- Either wire it up as `REVIEW_adversarial.md` section (a) describes (a text-only step that feeds it a phrase and an LLM; it outputs EQ/reverb numbers and never hears the song), or remove it from `mix-auto` and set `"bakeoff_include": false`. Leaving it as is gives a guaranteed `fail:2` row.

### 19. `tools/run_fxnorm.py:20-28`: it looks for stems that cannot exist yet, and finds the wrong thing [ran]
- In `mix-auto` the runner starts `htdemucs-4`, `fxnorm`, `megami` together (default `--light-workers 3`; manifest order is htdemucs-4, fxnorm, megami, stemfx). `fxnorm` checks for `<song>/htdemucs-4/**/*.wav` at start-up, before Demucs has written anything, **except** that `htdemucs-4/input_copy/<song>.wav` (item 16) already exists, so `any(d.rglob("*.wav"))` is true and `stems_from` points at the folder holding the original song.
- Nothing downstream uses `stems` anyway (it only goes into `settings.json`).
- Fix: in `run_bakeoff.py` add a `depends_on` for mixers on `htdemucs-4`, run Demucs first and only then the mixers, and pass the stems folder explicitly (`--stems <dir>`) to MEGAMI.

### 20. `scripts/sync_off_pod.sh:36-43` and `run_bakeoff.py:351` [read]
- `mkdir -p "$(dirname "$DEST")"` makes the parent, not `$DEST`; the tar fallback `tar -C "$DEST" -xf -` fails if `$DEST` does not exist. For `user@box:` destinations `mkdir -p` runs locally on the pod, which is meaningless.
- `runpodctl send "$OUT"` (line 30) blocks until a receiver connects, so a pod that ends up there waits forever at full price unless something kills it.
- `subprocess.run(cmd, check=False)` (`run_bakeoff.py:351`) throws away the sync exit code. A failed sync looks like success. Return its rc.
- `rsync -avP` is the wrong default for the 8 pods anyway (MV item B1); if kept use `rsync -a --exclude input_copy --partial` and verify a checksum list.

---

# C. Formats, sample rates, bit depth, lengths

### 21. Stem splitters do not preserve the source rate, level or format [read]
- `audio-separator` 0.49.1 (current on PyPI) defaults: `--output_format FLAC` (not WAV), `--sample_rate 44100` (forces 44.1 kHz), `--normalization 0.9` (peak-normalizes each stem to 0.9, so stems do not sum back to the song), written with pydub (16-bit). `manifest.json` `run_command` for `bs-roformer`, `mel-roformer` and `karaoke` passes none of those flags. The three splitters write FLAC at 44.1 kHz and re-leveled.
- Fix: add `--output_format WAV --normalization 1.0 --sample_rate <source rate>` to the three `run_command`s (the runner can fill the source rate; `soundfile.info`). The CLI has no bit-depth option in 0.49.1; if 24-bit matters, use the Python API or write with `--use_soundfile`.
- `demucs -n htdemucs` (4.1.0): writes 16-bit WAV at 44.1 kHz by default and resamples a 48 kHz input. Add `--float32` (or `--int24`) and `--clip-mode clamp`; to keep the input rate, resample the output back with ffmpeg and confirm lengths.
- `htdemucs-4` weights: the manifest downloads `955717e8-8726e21a.th` into `$MODEL_ROOT/demucs/hybrid_transformer/`, but the command sets `TORCH_HOME="$MODEL_ROOT/torch"`, where Demucs looks in `$TORCH_HOME/hub/checkpoints/`. It never finds the pre-fetched file and downloads it again (84 MB, harmless but wrong). Change `dest` to `torch/hub/checkpoints/955717e8-8726e21a.th`.
- Add the check MV Editor asked for: after every splitter, `sum(stems)` against the source, and assert same length (`abs(len(stem) - len(src)) <= 1` sample after resampling to a common rate).

### 22. Input file format [read + ran]
- `run_pyloudnorm.py:16` and `band_mask.py:28` use `soundfile.read`. libsndfile cannot read m4a or aac. If a song arrives as m4a the two pure-measurement tools fail while librosa (ffmpeg via audioread) works, and then the numbers disagree across tools.
- `run_pyloudnorm.py:19` raises `ValueError` for audio shorter than 0.4 s (fine), and for 2-channel input passes a (n, 2) array (fine, I ran it: `-11.99 LUFS` for the tone).
- Fix: in the kit, convert each song once to 24-bit WAV at its native rate (`ffmpeg -i in -c:a pcm_s24le out.wav`), hash it, and give every tool that file. It also fixes "same bytes on every pod".

### 23. `tools/run_pyloudnorm.py:20`: "peak" is sample peak, and nothing is per-stem [read]
- Only the whole song, no true peak, no loudness range, no per-stem values (MV Editor item 4). The reply to Taurean described the loudness meter as measuring "the song and each part"; the code measures the song only.
- Same for `run_librosa.py`: the plan told Taurean it reports tempo, **key** and bass/mid/high; the code reports length, tempo, beat count and RMS. No key.
- Same for the band-energy check: the plan said it "shows where parts pile up in the same pitch range, like the bass and kick fighting each other". `band_mask.py` analyses the full mix only, so it cannot show overlap between parts. It needs the stems from a splitter.

### 24. `tools/run_dasp.py:34` and `bounce.py`: files written as float32 [read]
- `torchaudio.save(path, tensor, sr)` on a float tensor writes 32-bit float WAV, with no clipping protection. Fine for analysis, but state it. `torchaudio.load` of mp3 depends on the ffmpeg backend.
- `torchaudio >= 2.9` needs `torchcodec` for `load`/`save`. The venvs get torchaudio from the cu124 index (2.6, fine), but any package that pulls PyPI torch will upgrade it. After each install do `uv pip check` and print `torch.__version__`.

---

# D. Launcher, installs, runner details

### 25. `pods/launch_pods.py:251-264`: one network error orphans the pods that already started [read]
- `create_one` has no try/except, and `gql` only catches `HTTPError` (line 67). A timeout or `URLError` in one thread makes `f.result()` (line 255) raise in the main thread. The loop stops; `launch_result.json` is never written. The other seven creates keep running in the executor threads. You would have billed pods with no record of their ids.
- Fix: wrap `create_one` in `try/except Exception as e: return {"pod_id": ..., "api": {"error": repr(e)}}`, and append each result to `launch_result.json` as it arrives (flush each time). Print the pod ids at once.

### 26. `pods/launch_pods.py:166` prints a command that does not exist [ran]
- `python3 download_weights.py --only ...` fails: the file is `scripts/download_weights.py` (the root has `download_weights.sh`). Use `bash download_weights.sh --only ...`.
- `--sync-dest $SYNC_DEST` with `SYNC_DEST` unset leaves `--sync-dest` with no argument, so `argparse` errors (`run_bakeoff.py:276`).
- `--only` (line 240) filters the pods but the table still prints the full-run totals (`totals`, lines 157-158). The "TOTAL COST" is wrong for a partial run.

### 27. `pods/install_pod.sh:30-32`: a missing install script is a warning, then `DONE` [read]
- `print("MISSING", script); continue` then `print("DONE", pod_id)`. Every venv name currently maps to an existing script (I checked all eight pods), so it is not firing now, but it will on the first typo. Make it `sys.exit(f"missing {script}")`.
- `mix-auto` installs the whole `split` venv (audio-separator[gpu] with `onnxruntime-gpu`, `diffq` build, numpy>=2) only to get the `demucs` command (`install_split.sh:12`). Make a `demucs`-only venv to save install minutes on that pod.
- `install_split.sh:12` installs `ffmpeg-python`, which is only a Python wrapper. It is not the `ffmpeg` binary. audio-separator checks for ffmpeg at start-up and stops without it; `librosa` mp3 loading and `run_banquet.py` need it too. Nothing in the repo runs `apt-get install ffmpeg`. I could not confirm whether the pod image has it. Add `apt-get update && apt-get install -y ffmpeg libsndfile1 sox` to the pod boot (and `sox` is a dependency of `multiafx`, which StemFX pulls).

### 28. `install/install_mix_dasp.sh:17-21`: ST-ITO is installed into the dasp venv [read]
- ST-ITO is dropped (reference song). `pipx git+https://github.com/csteinmetz1/st-ito.git || true` pulls its own pinned dependencies into the same venv that Text2FX's partner `dasp` runs from. Risk: it downgrades or upgrades torch/numpy under dasp. Remove lines 17-21.

### 29. `run_bakeoff.py:193-231`: relative `--out`/`--model-root` are resolved against two different directories [read]
- Subprocesses run with `cwd=str(HERE)` (line 231) but the paths put into the command are whatever string was passed. `--out out` creates `<song>/<tool>` relative to the shell you launched from (the runner) but the tool writes relative to `HERE`. Defaults are absolute, so only a hand-typed relative path hits this.
- Fix: `Path(args.out).resolve()` etc. in `parse_args`.

### 30. `run_bakeoff.py:94-98` `expand()` replaces `$SONG` inside `$SONG_DIR` and `$SONG_OUT` [ran]
- Mapping order is SONG, OUT, ..., SONG_DIR, SONG_OUT. `expand('--input_dir "$SONG_DIR" --o "$SONG_OUT"', ...)` gave `"/s/a.wav_DIR"` and `"/s/a.wav_OUT"`; `$OUT` likewise eats `$OUT_ROOT`-style names. Only `scnet` and `checklist`/`bounce` use these and they are dropped or not run on pods, so it does not break the plan, but fix it: sort keys by length, longest first.

### 31. `run_bakeoff.py:317-322`: an exception in `run_one` kills the whole run [read]
- `f.result()` re-raises. `run_one` itself can raise (for example `log_path.write_text` on a full disk, `os.symlink` race, a `KeyError`). One failure aborts every remaining tool and song, and `results.csv` is only written at the end (line 339), so nothing is recorded. Wrap `run_one` in try/except returning a `fail:exception` row, and write `results.csv` after every tool (append mode).

### 32. `data_root.py` and `scripts/data_root.sh` [read]
- Consistent with each other (both prefer `/runpod-volume`, else `/workspace`). Note `download_weights.py:184` uses `os.environ.get("MODEL_ROOT", ...)`, `run_bakeoff.py:262` uses `data_root.path(...)`, which also checks `MODEL_ROOT`. Same result. No bug. (`launch_pods.py` sets `DATA_ROOT=/workspace` so `/runpod-volume` is not used.)

---

# E. Config and docs that disagree

### 33. `manifest.yaml` is invalid YAML (and nobody reads it) [ran]
- 32 lines are of the form `torch: >=2.4 (cu124 wheels)` (first at line 67). A plain scalar cannot start with `>`; PyYAML raises `ScannerError ... expected chomping or indentation indicators`. `manifest.json` is the canonical one and fine. Either quote them (`torch: ">=2.4 (cu124 wheels)"`) or delete `manifest.yaml` (its own header says JSON is canonical).

### 34. `manifest.json` flags disagree with its own `trim` list and with `pods.json` [read]
- `trim.removed` lists `allin1`, `essentia`, and the plan says Voxtral is not in this run, but `allin1` and `llm2fx` and `voxtral` all have `"bakeoff_include": true` (`voxtral` and `allin1` too). `allin1` is in `pods.json` split-measure. Anyone running `run_bakeoff.py` without `--only` (for example the box checklist step) runs them.
- Decide and set the flags to match.

### 35. Docs vs `pods/pods.json` [read]
- `README.md:3` "nine-pod"; `SUMMARY.md:54` "nine Community Cloud pods", "runs 2-3 songs"; `SUMMARY.md:60` "40-67 minutes, $2.31-$7.04"; `PARALLEL_PODS.md:9,11,15,20,41-42,48-53,57,151`: nine pods, a Voxtral pod, 40-67 min, $2.31-$7.04, "2-3 songs", Voxtral 80 GB disk. `pods.json`/`pods.yaml`: 8 pods, no Voxtral, "3-4" songs, 30-55 min, $1.62-$4.86, total download 158.8 GB.
- `PARALLEL_PODS.md:32` split-measure lists no All-In-One; `pods.json`/`pods.yaml` do (MV also saw this). `pods.json` `alternatives` text still says "40-62 minute window".
- `README.md:42` example `--only music-flamingo voxtral` uses a dropped tool.
- `pods.yaml` matches `pods.json` for tools, card ids and download sizes (I diffed all 8). Good.
- `PARALLEL_PODS.md:44` and `pods.json` `post` say checklist and bounce "run on the box". There is no command in any doc or script for that; `checklist.py` and `bounce.py` need `--song-dir`. Add a one-line example.

### 36. `prompts/listen_prompt.txt` is never read [ran]
- The prompt text is duplicated in `listen_infer.py:15-24`. I diffed them: identical today, but editing the file changes nothing. Make `listen_infer.py` read `prompts/listen_prompt.txt` (path relative to the repo) so there is one source, and save the exact prompt text used into each `listen_report.json` (already saved as `prompt`).
- The prompt asks the model about "too dull, too harsh", the vocabulary Taurean wants to avoid, and gives no measured numbers or Soundtrap control ranges (MV Editor item 8). Not repeated; just note the prompt file is the place to fix it and nothing uses it.

### 37. `verify_box.sh:22,35` [read]
- `py_compile` list omits `pods/launch_pods.py` and `data_root.py`. Line 35 runs the dry-run runner from the repo, which **overwrites `research/results_dry_run.csv`** (the runner writes there on `--dry-run`, `run_bakeoff.py:338`). Also `download_weights.py --dry-run` overwrites `research/download_dry_run.json`. Harmless, but be aware before diffing research files.

### 38. `pods.json` versus reality, small items [read]
- `mix-auto`: StemFX produces nothing (item 10), LLM2Fx is a stub (item 18), FxNorm needs real work (item 9). Only MEGAMI can produce a mix, after item 8. The pod would pay for Demucs plus one working tool. Consider merging it into `mix-text2fx` (both use 4090s), as `REVIEW_adversarial.md` also suggests.
- `mix-text2fx`: after item 11, `dasp` adds nothing.
- `download_gb` for mix-auto "StemFX 0.115 + MEGAMI 1.437 + FxNorm 0.020 + Demucs 0.084": MEGAMI's missing two checkpoints are not counted (item 8); StemFX downloads its SCNet separator (~214 MB) from GitHub at first use into `~/.cache/stemfx`.
- Every pod clones 24 repos. I measured shallow clones of the ones I fetched: `Step-Audio-R1` alone is **1.8 GB**, `FxNorm-automix` 109 MB, `MEGAMI` 98 MB, `MOSS-Music` 96 MB, `sam-audio` 40 MB, `SongFormer` 25 MB (without submodules), `text2fx` 15 MB, `beat_this` 12 MB. So every pod, including the one that does not need any, downloads about 2.2+ GB of code. On the 4090 mixers that is more than the weights they need (0.7 and 1.7 GB).

---

# F. Essentia is not wired in

State today: `manifest.json` essentia entry has `bakeoff_include: false`, `plan_status: out`, `weights: []`; it is not in `pods.json` or `pods.yaml`; `install_measure_essentia.sh` exists and is in `install/install_all.sh` group A only. `tools/run_essentia.py` exists and works only for loudness and tempo. To add it to the split-measure pod:

1. `manifest.json` essentia: set `"bakeoff_include": true`, `"plan_status": "in"`, drop `removed_reason`, and fix its `run_command` (it points at the dead `$CODE_ROOT/tools_wrapper`; the runner will use `tools/run_essentia.py` automatically because `runnable` is true, the venv `measure-essentia` is mapped and the wrapper file exists, so the manifest command is only a fallback).
2. `pods/pods.json` and `pods/pods.yaml`: append `"essentia"` to split-measure `tools` (`install_pod.sh` then picks the venv `measure-essentia` by itself; I checked the mapping logic). Update `download_gb` and the note.
3. **The reason for adding it is not implemented.** The wrapper (`run_essentia.py:19-30`) only computes `es.Loudness()` (an energy power-law value, **not LUFS**, so label it differently from pyloudnorm) and `RhythmExtractor2013` tempo. It has no key detection and no tagging. Add, per song:
   ```python
   key, scale, strength = es.KeyExtractor(profileType="edma")(audio)[:3]   # also try "bgate" for pop/rock
   report.update({"key": key, "scale": scale, "key_strength": float(strength)})
   ```
   The genre, mood, danceability, instrument and voice/instrumental tags need the TensorFlow build (`essentia-tensorflow`) plus `.pb` model files from essentia.upf.edu (for example `TensorflowPredictEffnetDiscogs` with the Discogs-EffNet embedding and the classifier heads). Neither the package choice (`install_measure_essentia.sh:11` tries `essentia` first, and `essentia-tensorflow` only as a fallback) nor the model files (`weights: []`) are in the manifest, so tags will not run until both are added. Do not install both packages into one venv.
4. `install_measure_essentia.sh:11-13` only warns on failure and still prints DONE; then `run_essentia.py` exits 2 on import. Make the install fail loudly.
5. Python/wheel note: the newest PyPI build (`2.1b6.dev1438`) ships only a cp314 wheel. For Python 3.11, uv should resolve to `2.1b6.dev1389` (it has cp311 manylinux wheels). It is a pre-release version; if uv refuses, add `--prerelease=allow`. [infer, not run]
6. Duration line `run_essentia.py:20` hard-codes 44100 (MonoLoader default rate), which is correct; keep it, but it is the loaded length, not the file's.
7. Sample the pod: add to the smoke test `python -c "import essentia.standard as es; es.KeyExtractor"`.

---

# G. Version pins and conflicts, one place

| venv (pods) | Pinned by | Conflict or risk |
|---|---|---|
| `split` (split-measure, mix-auto) | audio-separator 0.49.1 needs numpy>=2, scipy<2, torch>=2.3, `onnxruntime-gpu`, `diffq`, `samplerate==0.1.0`; demucs 4.1.0 | OK together, but defaults write FLAC/44.1 kHz/normalized (item 21); needs the ffmpeg binary (item 27) |
| `measure` (beat-this, pyloudnorm, librosa, band-mask) | beat_this wants torch, torchaudio, einops, rotary-embedding-torch, soxr | OK. Beat This! decodes with `torchaudio.load`, falls back to soundfile then madmom |
| `measure-songformer` | SongFormer `requirements.txt`: torch 2.4.0, transformers 4.51.1, numpy 1.25.0, huggingface-hub 0.30.1, lightning 2.5.1 | `-r requirements.txt || true` replaces the cu124 torch 2.6 with PyPI torch 2.4.0; works, but then submodule imports need `PYTHONPATH` (item 7) |
| `measure-allin1` | NATTEN source build, madmom | install can take 10-30 min or fail; drop it (MV) |
| `split-sam` | torchcodec, imagebind, laion-clap (git), transformers>=4.54 | may replace torch (item 12) |
| `mix-text2fx` | msclap: numpy<2, librosa<0.11, transformers<5; Text2FX README says Python 3.9 | uv will re-resolve; run `uv pip check`; text2fx `requirements.txt` also pulls `gradio` and `jupyter` (a lot of install time) |
| `mix-dasp` | dasp-pytorch needs only torch, numpy, scipy | ST-ITO pollutes it (item 28) |
| `mix-stemfx` | stemfx 0.2.0: numpy<2.0; multiafx needs `sox`, `audiomentations`, `loudness` | needs SoX binary and the 10 s / reference limits (item 10) |
| `mix-megami` | frozen py3.13 requirements | item 4 |
| `mix-fxnorm` | torch==1.9.0, setuptools==59.5.0, soxbindings, aubio | cannot work in this venv (item 9) |
| `listen-nvidia` | transformers recent enough for `musicflamingo` | verify import after install (item 14) |
| `listen-moss` | torch 2.9.1+cu128, transformers 4.57.1, torchcodec 0.9, Python 3.12 recommended | MV B4 |
| `listen-step2` | `transformers==4.49.0` | install script is fine; loader is not (MV) |

---

# Order to fix, shortest path to a run that produces something

1. Items 1, 2, 3 (uv, hf bootstrap, install checks) and the launcher items from MV (control plane): nothing runs without these.
2. Items 5, 6, 7 (band-mask, Beat This!, SongFormer) and 14 (listener loaders): these give the cheap tools and listeners a real chance.
3. Items 8, 12 (MEGAMI, SAM-Audio) and decisions on 9, 10, 11, 13, 18 (FxNorm, StemFX, dasp, Text2FX prompts, LLM2Fx): StemFX and dasp cannot produce a mix as designed; FxNorm and LLM2Fx need real wrapper work.
4. Items 15-17 (honest status, no input symlinks, honest checklist) so the results page can be trusted.
5. Items 21-23 (stem format, loudness details) so the outputs drop into Soundtrap and line up.
6. Docs and flags (33-36), Essentia (section F).

Files I did not need to change or that had no problems: `scripts/upload_gdrive.sh`, `scripts/verify_hf_repos.py`, `data_root.py`, `data_root.sh`, `pods/pods.yaml` (matches `pods.json`), `pods/run_pod.sh`. Not read in detail because dropped and not in any pod: `install_split_scnet/audiosep/banquet`, `install_listen_kimi/minicpm/mimo/gemma/voxtral`, `install_mix_diffmst`, `tools/run_audiosep.py`, `run_banquet.py`, `run_st_ito.py`, `run_diff_mst.py`, `TWO_POD_BREAKDOWN.md` (the older plan).
