# Review of the 8-pod RunPod audio bake-off (MV Render Operator)

Reviewer: MV Render Operator (GPU side). Date: Wed Dec 9, 2026, ~2:05-2:30 PM ET.
Scope: `pods/pods.json`, `pods/launch_pods.py`, `pods/install_pod.sh`, `pods/run_pod.sh`, `PARALLEL_PODS.md`, plus the files they call (`run_bakeoff.py`, `tools/listen_infer.py`, `install/_common.sh`, `install/install_listen_*.sh`, `scripts/download_weights.py`, `scripts/sync_off_pod.sh`, `manifest.json`).
Nothing was launched, rented, created or terminated. Only read-only calls were made: RunPod GPU catalog and GraphQL balance/pod list, Docker Hub / Hugging Face metadata. No key was printed. I did not edit your files.

Verdict: **not ready to launch.** Rental is a single `--go` call, but nothing after it exists. Pods get created, sleep, and bill. There is no way to get code onto them, run on them, pull results off, or turn them off. Step-Audio-R1.1 and Step-Audio-2-mini, as coded, cannot produce a report.
Things that were right: the per-pod VRAM sizing is sane (R1.1 does fit 96 GB), the no-shared-volume idea is sound, `--go` is opt-in, and the sizes in `pods.json` match the HF repos to the byte.

Live facts I pulled (2:05-2:08 PM ET today):
- RunPod balance **$9.06**, no pods running, spend $0/hr.
- Catalog `availability` flaps within seconds. Over four polls 9 seconds apart, A100-SXM 80 went LOW to NONE, 4090 went LOW to NONE, RTX PRO 6000 Workstation went LOW to NONE. A6000 was NONE in three polls but showed LOW when `launch_pods.py --check-stock` ran a minute later. So `availability` is not a gate; only the create call tells the truth.
- Prices still match `pods.json`: A6000 $0.33, 4090 $0.34, A5000 $0.16, PRO 6000 SE/WS 96 GB $1.69, PRO 6000 Max-Q 96 GB Community **$1.64**, A100-SXM 80 GB $1.39, Secure A40 $0.59.
- `pods.json` prices are from Nov 23 (16 days old).

---------------------------------------------------------------------
## BLOCKERS (fix before any `--go`)

### B1. Pods are created idle with no control plane: no code, no SSH, no run, no copy-back
- `pods/launch_pods.py:189` sets `dockerArgs: "bash -lc 'sleep infinity'"`. That replaces the `runpod/pytorch` image's default `/start.sh`, which is what starts sshd and the proxy services. `startSsh: True` (line 188) and `ports 22/tcp` (line 186) therefore do nothing. No `PUBLIC_KEY` env is set either (lines 190-199).
- `PARALLEL_PODS.md:140-150` says "on each pod, after the bake-off scripts are on the disk". Nothing puts them there. `manifest.json`, `scripts/`, `install/`, `tools/`, and the songs are never delivered.
- Copy-back targets `user@box:/workspace/audio-bakeoff/results` (`README.md`, `scripts/sync_off_pod.sh:36-43`). Pods would need a route and an SSH key to the box. Neither exists, and the box is not reachable from the internet. The fallback `runpodctl send` (`sync_off_pod.sh:30`) prints a one-time code that someone has to `runpodctl receive`; with no exec channel into the pod, nobody can read it.
- Net effect of `--go` today: 8 pods x idle. At the planned primaries that is about **$4.35/hr (~$0.07/min)** for nothing.
- **Fix:** reuse the pattern we already paid to debug in the fp8 kit:
  - `commercials/runpod_test_fp8/batch_runner.py:669-683` (`pod_body`: ship the kit as `KIT_B64` env, start `nohup setsid bash setup_pod.sh`, then `exec /start.sh`);
  - `pod/status_server.py` (serves `/status`, `/log`, and file pulls on one proxy port, with an `X-Token`);
  - `pod/setup_pod.sh:42-57` (in-pod deadline).
  The box then drives everything over `https://<pod>-<port>.proxy.runpod.net` with a custom User-Agent. No SSH is needed and pods never need to reach the box.
- Put the song list (name + sha256 + duration) inside the kit so every pod gets the same bytes. As it stands, songs are passed by hand per pod (`run_pod.sh:9-10`) and the plan never says which 3-4 songs. See also S1.

### B2. There is no terminate, deadline, cap, or verification anywhere
- `grep` for terminate / podTerminate / deadline / nohup / setsid across `pods/`, `scripts/`, `run_bakeoff.py`, and `install/` returns nothing. `launch_pods.py` has only a create mutation (lines 203-220). The only "shutdown" is a human remembering.
- Pods end in `sleep infinity`, so a finished or failed pod keeps billing until someone deletes it.
- **Fix, all of these (each one is a lesson from Nov 23-24):**
  1. Launcher runs detached: `nohup setsid python3 launcher.py ... &`, logging to a file, so a dropped chat session cannot orphan pods.
  2. In-pod self-terminate at `DEADLINE_EPOCH` using the pod's own injected `RUNPOD_API_KEY` and `runpodctl remove pod $RUNPOD_POD_ID` (copy `setup_pod.sh:42-57`). Set per pod as `create_time + max_minutes + 3 min`, so a dead launcher cannot cause an unbounded bill.
  3. Box-side **terminate, not stop** (stopped pods still bill volume storage), then poll `GET /pods/{id}` until 404/TERMINATED (copy `batch_runner.py:708-722`). Report "NOT CONFIRMED" loudly if it does not verify.
  4. Cap computed per own pod as `sum(elapsed x rate)` for pods whose name starts with a bake-off prefix. Do not use balance drop (other chats share the balance; this was the $0.63 / unknown-pod incident). Add a balance floor (suggest refuse to create if balance < $2.00 + remaining need; today $9.06).
  5. Tag every pod name `bakeoff-<runid>-<podid>`. Only ever touch pods with that prefix; never anything else on the account (the two EXITED pods `deh2v4uio1u7e8`, `ng5ih1nq64pt0a` are not ours).
  6. Fail-fast timers, same as the fp8 kit: 10 min no contact on the status port, 10 min no progress, 15 min on one env step, plus an outer bound per pod (see estimate table).
  7. Dry-run mode that does everything except rent (see O2).

### B3. Step-Audio-R1.1 has no working run path in these files
Four separate faults, any one of which ends in a failed or silently wrong report:
1. **Wrong backend selected.** `run_bakeoff.py:131-132` only adds `--prefer-vllm` for `voxtral`. `step-r11` goes through the plain Transformers path (`tools/listen_infer.py:50-104`). The install script installs plain `transformers` (`install/install_listen_step_r1.sh:11-12`), not vLLM.
2. **Transformers path cannot load it.** `listen_infer.py:55` calls `AutoProcessor.from_pretrained(...)` first. The R1.1 repo (verified from the HF file list) contains no processor / preprocessor config at all, only `configuration_step_audio_2.py` and `modeling_step_audio_2.py`. It raises, and the output is `MODEL FAILED`. Step-Audio-2-mini has the same repo shape (no processor files), so **`step-mini` fails the same way** (see M5).
3. **The vLLM path in `listen_infer.py:107-122` is wrong even if it were reached.**
   - It starts an in-process `LLM(...)` per song (a 67 GB reload every song) with no `gpu_memory_utilization`, no chat template, and `max_model_len=32768` (line 109).
   - It passes the audio as a **path string** (line 114); vLLM wants the audio data.
   - On any exception it **silently falls back to text-only generation** and returns "NOTE: ... audio may not have been consumed" as a successful report (lines 120-122). That would be a made-up review of a song the model never heard, recorded as `status=ok`.
   - Stock vLLM does not know `StepAudio2ForCausalLM`; StepFun's model card says a customized vLLM is required.
4. **The image/torch is wrong for this card.** See B4.
- **Fix (follows the official card at https://huggingface.co/stepfun-ai/Step-Audio-R1.1 and the client in `stepfun-ai/Step-Audio-R1/stepaudior1vllm.py`):**
  - Image `stepfun2025/vllm:step-audio-2-v20250909` (only 2 tags exist; this is the newer). Serve with `vllm serve /workspace/models/hf/stepfun-ai/Step-Audio-R1.1 --served-model-name Step-Audio-R1.1 --host 127.0.0.1 --port 9999 --trust-remote-code --interleave-mm-strings --tensor-parallel-size 1 --max-model-len 32768 --max-num-seqs 4 --gpu-memory-utilization 0.90 --chat-template <the template from the card, saved to a file>`. The card's own examples use `--max-model-len 16384` / `65536` on **4 GPUs** (tested on 4x L40S/H100/H800/H20). Single-96 GB is our deviation, not StepFun-verified.
  - Write a small client that talks to `localhost:9999/v1/chat/completions` **from inside the pod**: audio split into <=25 s WAV chunks, sent as `{"type":"input_audio","input_audio":{"data":<b64>,"format":"wav"}}`, assistant prefill `<think>\n`, `stop_token_ids=[151665]`, `max_tokens` about 12000 (the card's example uses 32000, which exceeds the context at 32k). Fail the take if the response has no non-empty answer after `</think>`; never fall back to text-only.
  - Run it **in-pod, not through the proxy**. The RunPod proxy hard-times-out at **100 s** with a 524 (https://docs.runpod.io/pods/configuration/expose-ports), and a reasoning request will not start streaming that fast.
  - Send all 3-4 songs concurrently (`--max-num-seqs 4`). Decode is memory-bandwidth bound, so 4 streams take roughly the time of 1.

### B4. The single container image/torch cannot run on the Blackwell card (or follow the model cards)
- One image for every pod: `launch_pods.py:28-31,181` = `runpod/pytorch:2.4.0-py3.11-cuda12.4.1-devel-ubuntu22.04` (a Sept-2024 image, 7.43 GB compressed). `install/_common.sh:8-9` defaults every venv to `TORCH_CUDA=cu124`.
- RTX PRO 6000 Blackwell is sm_120. It needs CUDA 12.8+ and a torch built for it (cu128). cu124 torch fails with "no kernel image is available". The R1.1 pod would die at its first CUDA call.
- Other cards: A6000 (sm_86) and 4090 (sm_89) work with cu124, but **cu128 wheels run on all three** (sm_75 to sm_120). Simplest fix: `TORCH_CUDA=cu128` everywhere.
- Model-card requirements that conflict with the current installs:
  - MOSS-Music wants Python **3.12** and `torch==2.9.1+cu128` via `-e ".[torch-runtime]"` with the cu128 index, and "strongly recommends SGLang serving" for best quality. `install_listen_moss.sh:8-18` installs generic cu124 torch + plain transformers on Python 3.11.
  - Step-Audio-2-mini pins `transformers==4.49.0` and needs the Step-Audio2 repo's own `examples.py` / StepAudio2 class (`install_listen_step2.sh:13` pins correctly).
  - Music Flamingo needs `MusicFlamingoForConditionalGeneration` (card), AF-Next uses `AutoModel` + `AutoProcessor` with `repetition_penalty=1.2` (card). The generic loader in `listen_infer.py:59-63` tries `AutoModelForCausalLM` then `AutoModel` and uses `max_new_tokens=800` (line 88); it may load a model without its generate head. Test each on a short clip before the real run.
- **Fix:** per-pod `image` field in `pods.json` (and `launch_pods.py:181` reading it): `stepfun2025/vllm:step-audio-2-v20250909` for R1.1, `runpod/pytorch:2.8.0-py3.11-cuda12.8.1-cudnn-devel-ubuntu22.04` (10.05 GB, exists on Docker Hub) or the current cu128 tag for the rest. Pin tags (no `latest`). For the Blackwell pod also pass `allowedCudaVersions: ["12.8","12.9","13.0"]` (documented create-pod field; the stepfun image sets `NVIDIA_REQUIRE_CUDA=cuda>=12.8`, so an older-driver host fails container start).
- **sm_120 risk on the StepFun image (unverified):** it is the upstream vLLM Docker base (CUDA 12.8.1, torch 2.8-dev cu128, FlashInfer 0.2.11, Python 3.12, 12.77 GB compressed), then StepFun uninstalls vLLM and rebuilds it from their `step-audio2-mini` branch. The image config does not show the CUDA arch list used for that rebuild. It may work (PTX JIT) or may throw "no kernel image". I could not test without renting. So this pod gets a smoke test in its first 2 minutes (import vllm, tiny CUDA op) and a fallback card (B3/S2).

### B5. SAM-Audio is gated and our token is refused
- `facebook/sam-audio-large` is `gated: manual`. With the box's `HF_TOKEN` (valid, resolves to the account), the model API answers 200 but `resolve/main/config.json` and `resolve/main/checkpoint.pt` both return **403**. The manifest note "token could read the model card HTTP 200" is true of the card only (`manifest.json` sam-audio `special_setup`). The 14.86 GB download will fail on the pod, and the split-measure pod loses SAM-Audio.
- **Fix:** accept the license on the account behind the token before launch, then re-run `curl -I` on the checkpoint (expect 302/307, not 403). Or drop SAM-Audio from this run.
- Also, `HF_TOKEN` never reaches pods: `launch_pods.py:190-199` has no token entry, and the comment at line 249 refers to `BAKEOFF_PASS_TOKEN`, which no code implements. Pass it as a pod env var (use a read-only fine-grained token, redact it in all logs/payload prints as `batch_runner.py` `redact()` does) so downloads are authenticated. Anonymous pulls from shared community IPs risk 429s with 8 pods at once. Note R1.1 itself is **not** gated on HF today (`gated: False`); the manifest's `"gated": "auto"` is stale.

---------------------------------------------------------------------
## SERIOUS (fix before launch; each can cost a rerun or silently ruin results)

### S1. Copy-back is end-of-run only, unverified, and collides across pods
- `run_bakeoff.py:342-351`: a single sync after all songs, `check=False`. If it fails nothing notices and the pod idles. Nothing verifies size or hash before teardown.
- 8 pods all write `out/results.csv` (`run_bakeoff.py:336-339`) and `sync_off_pod.sh:39` rsyncs `$OUT/` into the **same** `$DEST/`. Last pod wins; 7 status tables vanish. Same for `out/<song>/htdemucs-4/`, which is produced by both `split-measure` and `mix-auto`.
- **Fix:** destination `results/<podid>/`; after **each song** write a `manifest.json` of `{path,size,sha256}`; box pulls files from the status server incrementally (custom UA: `User-Agent: bakeoff-fetch/1.0`; Cloudflare returns 403 code 1010 to Python's default `Python-urllib` UA on `*.proxy.runpod.net`), re-hashes locally, and only then marks the song "safe". Terminate only after every expected file is verified, or the deadline hits (then pull whatever exists first). Keep proxy transfers streaming (bytes within 100 s) and compress stems (FLAC) or skip stem WAVs that are not needed.

### S2. Fallback logic can overspend, picks silently, and does not retry
- `launch_pods.py:216-220` (`create_one`) picks a card once and sends one create. On a 400 "no instances available" it just prints `FAILED` (lines 259-261). No retry, no next card, no backoff. With stock LOW and flapping (see live facts), expect some of 8 simultaneous creates to fail.
- `pick_card` (lines 90-136) falls through Community prefs to Secure fallbacks, then "any in-stock Secure version of any pref" (line 128). That means it can pick:
  - Community 5000 Ada **$0.49**, 6000 Ada **$0.74**, L40S **$0.79**;
  - Secure 6000 Ada **$1.09** / Secure L40S **$1.09**.
  None of those are in the approved list ($0.33-0.34, $1.69, Secure A40 $0.59). `pods.json` lines ~46-79, 103-123.
- It also treats any non-NONE availability as OK, even though it flips LOW/NONE within seconds.
- **Fix:** put an explicit per-pod ordered list with a hard price ceiling per pod, and loop `create` through the list on 400/no-capacity with jittered backoff (e.g. 3 passes over the list, 20-30 s between passes), stopping at the first success. Log the card/cloud/price actually obtained and abort if `cost` returned by the API exceeds the ceiling.
  - Listeners / split-measure: A6000 $0.33 -> 4090 $0.34 (OK only for Music Flamingo and AF-Next, which are 16.5 GB in bf16; not MOSS 18.1 GB or Step-mini 17.9 GB + token2wav on 24 GB) -> Secure A40 $0.59 -> stop and ask. If you want $0.49 5000 Ada (32 GB, fits all) in the list, that needs your OK; I would allow it. L40S / 6000 Ada / any $1.09 stays out.
  - Mixers: 4090 $0.34 -> A5000 $0.16 (already listed; both 24 GB).
  - R1.1: PRO 6000 SE $1.69 -> PRO 6000 WS $1.69 -> **Max-Q 96 GB $1.64 (Community, cheaper, add it)** -> A100-SXM 80 GB **$1.39** (weights 62.4 GiB leave about 13 GiB of an 80 GB card: `--max-model-len 16384 --max-num-seqs 2 --gpu-memory-utilization 0.95`; tight and untested, but it is sm_80 so no Blackwell risk and its 2.0 TB/s bandwidth decodes faster). Do not spill above $1.69 without asking.
- Stagger creates 2-3 s apart (`launch_pods.py:251` fires all 8 at once with `ThreadPoolExecutor`). RunPod does not publish a create rate limit, so treat 429/5xx as "retry with backoff".

### S3. Download step has a skip bug and needless work
- `download_weights.py:86-92,119-120`: if **any** one weight file over 1 MB exists in the target dir the whole model is "skip". A partial download (say shard 1 of 7) is treated as complete on a re-run, and the next stage then loads a truncated model. Fix: always call `hf download` (it is itself resumable), then compare file list and sizes with the HF tree / `model.safetensors.index.json`.
- Lines 249-251 clone **all 23** `code_repos` on every pod regardless of `--only` (with submodules). Filter to the tool's own repos.
- Line 132 uses `HF_HUB_ENABLE_HF_TRANSFER=1`. Current `huggingface_hub` uses Xet by default and the old flag is a no-op; whichever the pod gets, log `hf --version` and the measured MB/s in the first 60 s. Set `HF_XET_HIGH_PERFORMANCE=1` for the 67 GB pull.
- **Set `HF_HOME` on the volume** (e.g. `/workspace/hf-home`). `containerDiskInGb` is only 20 (`launch_pods.py:182`) and the default HF/Xet cache lives in `~/.cache` on that disk; a 67 GB pull can fill it ("no space left") even though `--local-dir` is on the volume.
- Disk: R1.1 `disk_gb 130` (`pods.json:592`) is fine: 67 GB model + vLLM compile cache + outputs. Mid pods 50 GB (16-18 GB model + venvs ~ 6-10 GB + outputs) is fine. split-measure 80 GB is fine. Mixers 40-50 GB fine.

### S4. Per-pod install and run are strictly sequential, unbounded, and one tool failure is not isolated
- `install_pod.sh:34` runs each install via `check_call` with no timeout; one failed script kills the lot (`set -e`) and there is no per-step log, timer, or retry. `allin1` needs NATTEN (a custom build; the manifest itself says "awkward", `manifest.json` allin1 `special_setup`) and can take 10-30 min or fail.
- `PARALLEL_PODS.md:126` lists All-In-One as **removed** ("same job as SongFormer, install is fussy"), yet `pods.json` (split-measure tools, line 38) still includes it. The doc says nine pods and Voxtral (`PARALLEL_PODS.md:9,41,92,151`); `pods.json` has eight and no Voxtral. Sync the plan or someone will launch the wrong set.
- **Fix:** drop `allin1`; per-step timers (the fp8 kit's 15 min per env step); start the model download in the background as soon as the pod boots and install in parallel; run each tool/song in its own subprocess with a per-tool timeout and record a failure instead of aborting the pod.

### S5. Step-mini, MOSS-Music, Music Flamingo, AF-Next: the generic loader is untested against the cards
- See B3.2 (Step-mini has no processor files). Others may load, but nothing shows they were ever run: `research/` has only dry-run output. Because every one of these is a pod-hour, run a **30-second clip** through each as the first thing the pod does after install (a smoke test that fails fast, ~$0.01), and make `listen_infer.py` return non-zero on any text-only fallback.
- `run_bakeoff.py` starts a new Python process per tool per song, so each listener reloads its model for each song: 4 x (load 1-3 min). Load once, loop songs inside the process.

### S6. Mixer pods: concurrency can OOM a 24 GB card
- `run_bakeoff.py:267` default `--light-workers 3`. All mixers are tier `light`, so MEGAMI (6-10 GB), StemFX (8-14 GB), FxNorm (4-8 GB) and Demucs (3-6 GB) can run together: worst case ~38 GB > 24 GB. Use `--light-workers 1` on 24 GB pods. Individually each fits 24 GB.
- `llm2fx` (`pods.json` mix-auto, `download_gb 0`) needs a local language model that is not on that pod; the runner "skips if none" (manifest note). It will burn time or skip. Either drop it from `mix-auto` or give it a model deliberately.
- `text2fx` is "Python 3.9 official; try 3.11 first" (`manifest.json`); budget for that install failing once.

---------------------------------------------------------------------
## VERIFIED FACTS (VRAM, model sizes, vLLM)

All sizes from the HF API on Dec 9 (byte totals, decimal GB), all bf16:

| Tool | Repo | Params | Repo size | Plan says | Match |
|---|---|---|---|---|---|
| step-r11 | stepfun-ai/Step-Audio-R1.1 | 33.49 B | 66.988 GB | 66.988 | yes |
| step-mini | stepfun-ai/Step-Audio-2-mini | 8.32 B | 17.884 GB | 17.884 | yes |
| music-flamingo | nvidia/music-flamingo-2601-hf | 8.27 B | 16.547 GB | 16.547 | yes |
| af-next | nvidia/audio-flamingo-next-hf | 8.27 B | 16.546 GB | 16.546 | yes |
| moss-music | OpenMOSS-Team/MOSS-Music-8B-Instruct | 9.05 B | 18.119 GB | 18.119 | yes |
| sam-audio | facebook/sam-audio-large | n/a | 14.861 GB | 14.861 | yes, but gated (B5) |

**R1.1 on one 96 GB card (answers Q1/Q4):** fits, with margin, in bf16.
- Weights 66.97 GB = 62.4 GiB. R1.1 config (`config.json`): 64 layers, 8 KV heads, hidden 5120 / 40 heads = head dim 128, so KV = 2 x 64 x 8 x 128 x 2 B = **256 KiB per token** (derived from the config, not a published number).
- 16k context = 4 GiB KV, 32k = 8 GiB, 64k = 16 GiB per sequence.
- At `--gpu-memory-utilization 0.90` of ~95.6 GiB (86 GiB budget): minus 62.4 weights minus roughly 4-6 for the 32-layer audio encoder, activations, and CUDA graphs leaves about **17-20 GiB of KV**, so about 65-80k tokens total across all sequences.
- Audio token rate from the config: 1500 frames per 30 s, adapter stride 2, so ~25 tokens/s (derived). A 4-min song is ~6,000 prompt tokens, 6-min ~9,000.
- Therefore: `--max-model-len 32768 --max-num-seqs 4` is sensible; the card's `16384` is fine for songs under ~5 min with ~10k tokens of thinking; `65536` (card source-build example) is not worth it on one card. `max_tokens` must be less than `max-model-len` minus prompt.
- The plan's `72-80 GB, 96 GB comfortable` is right. 80 GB cards are possible only at reduced settings (S2).
- Decode speed (my estimate, not measured): memory-bound, 67 GB per token step on 1.79 TB/s means a ceiling around 26 tok/s and ~18-22 real. Thinking + report of 3-8k tokens = 3-7 min per song if sequential; concurrent 4 songs about the same wall as 1.
- Startup: 67 GB read + compile + CUDA-graph capture, 4-12 min cold. Keep graphs (eager adds ~30-40% to decode time on a bandwidth-bound model with 64 layers); cap `max-num-seqs 4` to shorten capture. Readiness gate: poll `GET /v1/models` until 200, then **one real request** (a 5-second clip, `max_tokens 32`) must return text before any real job; fail-fast timer 15 min for load.

**24 GB cards (answers Q1, 4090 part):**
- Mixers on 4090/A5000 fit one tool at a time (estimates in the manifest are estimates, none measured). Not three at once (S6).
- Listeners on 24 GB: Music Flamingo / AF-Next (16.5 GB weights) probably fit for 4-min songs; MOSS-Music (18.1 GB) and Step-mini (17.9 GB) are marginal. The plan already uses 48 GB A6000 for them; only fall back to a 4090 for MF and AF-Next.

**48 GB A6000 listeners:** fit comfortably (16-18 GB weights, 30 GB headroom). SAM-Audio (14.9 GB checkpoint, 18-24 GB est.) fits the split-measure A6000 if run alone (`tier: heavy` runs one at a time, good).

---------------------------------------------------------------------
## OTHER RISKS

### O1. Eight simultaneous Community pods
Expect some creates to fail or to land on slow hosts; Community hosts vary 50-500 MB/s to HF and have no SLA. Plan for 1-2 of 8 needing a re-create (the fail-fast timer is what keeps that at ~$0.30). Do not let one slow pod hold the others hostage: pull each pod's results as soon as it finishes, and set a per-pod wall deadline (below).

### O2. Dry-run mode
`launch_pods.py` default is "plan-only", but it only prints a table. A real dry run should: (1) build each exact create body with tokens redacted; (2) run the proxy preflight with the custom UA (as `batch_runner.py` does against a fake pod id); (3) run `run_bakeoff.py --dry-run` and `download_weights.py --dry-run` per pod; (4) check each pod's `gpu_pref` ids exist in the live catalog (they all do today); (5) print per-pod ceiling price x deadline = max spend and the sum; (6) check the HF token can read every repo (SAM-Audio fails today); (7) check balance >= max spend + floor. Cost of all that: $0.

### O3. Song mismatch
No canonical song set is defined; pods are run by hand with `--songs ...` (`run_pod.sh:9-10`). Put `songs.json` (filename, sha256, seconds) in the kit; each pod verifies hashes before work and echoes them in `results/<podid>/manifest.json`; box compares across pods. `run_bakeoff.py:35-36` sanitizes names and truncates to 80 chars (two different files can collide). Use `s01..s04` ids. Limits: Music Flamingo / AF-Next accept 20 / 30 min (cards), R1.1 chunks at 25 s (client), so any song up to ~6 min fits the settings above.

### O4. Same prompt but not the same task
`prompts/listen_prompt.txt` / `PROMPT` in `listen_infer.py:15-24` goes to every listener (good for comparison), but R1.1 needs the `<think>` prefill and a larger token budget, AF-Next's card recommends `repetition_penalty=1.2`, and MOSS recommends SGLang. Record the actual settings per model in `settings.json` so scores are not "model" vs "my loader".

### O5. Cost estimate coverage (answers Q3 last part)
`pods.json` costs are exactly `total_minutes x rate` (e.g. R1.1 `1.69 x 25/60 = 0.70` to `1.69 x 45/60 = 1.27`). They exclude: container image pull before first contact (R1.1 image 12.8 GB compressed), the cost of a failed boot or re-create, time between the first and last pod finishing (each pod bills until it terminates), and teardown verification. Disk is negligible on a running pod (about $0.10 per GB-month for container + volume disk, roughly $0.02/hr for 130 GB; **verify in the console**) so "$0 storage" is fair for a 1-hour test as long as pods are **terminated** (stopped pods keep billing storage). No network volume is used (correct).

### O6. Boot-and-download time vs 30-55 min target (answers Q3)
Plan assumption: 150 MB/s (`pods.json:9`, measured on the box, not on RunPod hosts). Realistic community range 50-150 MB/s. R1.1 67 GB: 7.5 min at 150, 11 at 100, 22 at 50. Plan's R1.1 `boot` is 1-4 min; a 12.8 GB image pull plus extraction on a community host is usually 5-12 min.

---------------------------------------------------------------------
## CORRECTED ESTIMATE (assumptions shown)

Assumptions:
- Time billed from create (conservative; image pull may be partly unbilled).
- Boot/pull: 7.4 GB image 3/5/10 min; 12.8 GB StepFun image 5/8/15.
- HF download speed 150 / 100 / 50 MB/s (best / expected / bad).
- Install, vLLM load, and inference numbers are my estimates from model sizes, memory bandwidth and the install scripts; none were measured on RunPod. R1.1 decode ~20 tok/s.
- Models loaded once per pod (S5 fix applied); allin1 dropped; 3-4 songs of 3-5 min; copy-back and terminate verify each 1-2 min.
- Minutes shown as best / expected / bad.

| Pod | Card (rate) | Boot+pull | Bootstrap | Download | Install | Load | Run | Copy+kill | **Total min** | **Cost** |
|---|---|---|---|---|---|---|---|---|---|---|
| listen-step-r11 | PRO 6000 ($1.69) | 6/9/16 | 1/1/2 | 8/11/22 | 0 (image) | 3/5/10 | 4/8/15 | 2/2/3 | **24 / 36 / 68** | **$0.68 / $1.01 / $1.92** |
| split-measure (no allin1) | A6000 ($0.33) | 4/6/12 | 1/1/2 | 2/3/6 | 8/12/20 | incl. | 12/20/35 | 2/2/3 | **29 / 44 / 78** | $0.16 / $0.24 / $0.43 |
| listen x4 (MF, AF-Next, MOSS, Step-mini) | A6000 ($0.33) | 4/6/12 | 1/1/2 | 2/3/6 | 3/6/12 | 1/1.5/3 | 3/5/10 | 2/2/3 | **16 / 25 / 48** | $0.09 / $0.14 / $0.26 each |
| mix-text2fx | 4090 ($0.34) | 4/6/12 | 1/1/2 | 1/1/2 | 8/12/20 | incl. | 8/14/30 | 2/2/3 | **24 / 36 / 69** | $0.14 / $0.20 / $0.39 |
| mix-auto | 4090 ($0.34) | 4/6/12 | 1/1/2 | 1/1/2 | 10/14/22 | incl. | 8/12/25 | 2/2/3 | **26 / 36 / 66** | $0.15 / $0.20 / $0.37 |

If the listeners and split-measure land on Secure A40 ($0.59) instead: x1.8 on those rows.

- **Wall clock** = slowest pod + stagger: **best ~30, expected ~45-50, bad ~80 min**. The plan's 30-55 is the "best case plus a little"; add 15-25 min if any one pod needs a re-create (10 min fail-fast + new boot).
- **Cost, summed:**
  - Expected, all-A6000: R1.1 $1.01 + split $0.24 + 4 listeners $0.56 + mixers $0.40 = **about $2.2**.
  - Expected, listeners + split on A40 ($0.59): about **$2.8**.
  - Bad case on A40 plus one failed-boot reserve per pod (about $0.30 each, 8 pods, assume 3 fail): R1.1 $1.92 + split $0.77 + 4 x $0.46 + mixers $0.76 + $0.90 reserve = **about $6.3**.
  - So an honest range is **$2.2 - $2.8 expected, up to ~$6.3 worst case**, versus the plan's $1.62-$4.86.
- **Suggested hard limits** (per own pod, computed as elapsed x rate): R1.1 deadline 75 min (max $2.11); split-measure 70 min; listeners 60 min; mixers 65 min; **run cap $6.50**, balance floor $2.00 (today $9.06, so about $7 usable). Each pod's in-pod self-terminate = deadline + 3 min.
- R1.1 contingency: if the Blackwell smoke test fails, fall back to A100-SXM 80 GB ($1.39, tight) at the same $2.11 cap; if that fails too, stop that one pod and report (do not escalate to H100 $2.69 or H200 $3.59 without your say).

---------------------------------------------------------------------
## LAUNCH CHECKLIST (all of this costs $0)

1. Rebuild the kit around the fp8 pattern (B1/B2): `KIT_B64` env, status server with token, in-pod deadline, detached launcher, terminate + verify.
2. Per-pod `image`, cu128 torch, `allowedCudaVersions` for the 96 GB card (B4).
3. Accept SAM-Audio terms or drop it; pass `HF_TOKEN` to pods; set `HF_HOME` on the volume (B5, S3).
4. Write the R1.1 vLLM server + in-pod client with a hard "no text-only fallback" rule (B3). Write real loaders for Step-mini / MF / AF-Next / MOSS and a 30-second smoke test per pod (S5).
5. Drop `allin1` and `llm2fx` (S4, S6); `--light-workers 1` on 24 GB pods.
6. Ordered fallbacks with a price ceiling and retry/backoff on "no instances" (S2). Get Taurean's go on the price ceiling in writing (is $0.49 5000 Ada / $1.64 Max-Q / $1.39 A100 acceptable?).
7. Copy-back to `results/<podid>/`, per-song, hash-verified before terminate (S1).
8. Make the plan and `pods.json` agree (8 pods, no Voxtral, 3-4 songs) and refresh prices on launch day.
9. Run the dry run (O2) and read it. Then, and only then, ask for the go with the exact pod list, ceiling prices, and the $6.50 cap.

Sources used: RunPod docs (proxy limits: https://docs.runpod.io/pods/configuration/expose-ports; create/terminate pod API fields), HF model cards and repo file lists for all six models, StepFun `Step-Audio-R1` README and `stepaudior1vllm.py`, Docker Hub manifests for `stepfun2025/vllm` and `runpod/pytorch`, RunPod GraphQL catalog (read-only) at 2:05-2:08 PM ET Dec 9.
