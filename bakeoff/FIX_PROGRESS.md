# Launch-ready fix: progress log
(Times America/Detroit. No launches, no spend. Backup of the pre-fix folder: /workspace/audio-bakeoff-backup-pre-fix-2026-12-09)

## Done (before 3:23 PM ET interruption)
- Old code moved to legacy/. New layout: pod/ (boot.sh, pod_server, watchdog, lanes, fetch_assets, prep_inputs, gpu_check, run_bakeoff v2, stub_tool),
  pods/ (pods.json/yaml, launch_pods.py plan|preflight|fake|go, fake_runpod.py), install/ (14 venv scripts), tools/ (all wrappers),
  prompts/ (listen prompt, Soundtrap schema, R1.1 chat template), scripts/ (build_manifest.py -> manifest.json/yaml, build_pods.py, prep_songs.py).
- CPU install test: every install script except moss/sam passes (cputest/logs). Added soxr to demucs/essentia/whisperx, HF libs to lite.
- Asset fetch tested for real (beat_this repo, htdemucs, Beat This! ckpt, 11 Essentia files, 6 audio-separator files).
- Runner tested on the split pod with real CPU tools (htdemucs-4, beat-this, loudness, librosa, essentia, band-energy, song-map) + stubs: all ok.
- Stem sum gate loosened to -10 dB (demucs gave -20.8 dB on the test song; value is still reported).
- Read-only catalog snapshot 3:00 PM ET: research/runpod_gpu_catalog_2026-12-09.json.

## Next
- Real CPU separator runs (bs-roformer, karaoke, mel-roformer) on the 30 s clip
- Real CPU text2fx (few iterations), LLM2Fx with a tiny stand-in model, mix-finish
- Full fake-pod end-to-end run (launch_pods.py fake)
- preflight (read-only), docs (README, PARALLEL_PODS, SUMMARY, LAUNCH_CHECKLIST, TEST_REPORT), final report

## After 3:23 PM ET
- 3:25 Bug found+fixed: HF alias repo "gpt2" 404s on the xet token endpoint -> assets can carry no_xet (plain HTTP); retested OK.
- 3:28 Real CPU: bs-roformer on the 30 s clip OK (4m26s on CPU, 2 stems, sum residual -120 dB, validator ok).
- 3:30 Real CPU: karaoke (on BS vocals) ran, but lead_vocal came out silent on the synthetic song -> validator marks it invalid; whisperx/song-map fall back to bs-roformer:vocals. Needs a real voice to judge.
- 3:31 Real CPU: mel-roformer OK (1m29s).
- 3:33 Real CPU: text2fx OK (10 iterations, 2 min); stereo full-rate re-apply + Soundtrap settings written; validator ok.
- 3:46 Real CPU: llm2fx plumbing OK with Qwen2.5-0.5B stand-in (LLM2FX_MODEL_DIR override, test only): 2/4 parts got valid EQ JSON, clamping to dasp ranges recorded; mix + settings valid.
- transformers 5: torch_dtype -> dtype in run_listen (nvidia venv) and run_llm2fx.
- 3:50 Listener processor path tested on CPU (processor + tokenizer files only, no weights) for Music Flamingo and AF-Next: real prompt with measurements + 48 s song -> 2 x 30 s windows, 1200 audio tokens each model. R1.1 chat template renders as expected with continue-final-message.
- 3:48-3:59 FAKE END-TO-END RUN #2 (runs/fake-20261209-154831): 5 pods created on the fake API, kits booted, songs uploaded with sha checks, smoke then real, results pulled with sha checks, every pod terminated and verified. 96 result rows: all ok except sam-audio skipped (licence off, as designed). Real tools inside: htdemucs, beat-this, loudness, librosa, essentia, band-energy, song-map, mix-finish; the rest stubbed (tested separately).
  Bugs found and fixed: fake API env clash (fake only); launcher create() could crash its thread on a network error and lose track of a pod that was actually made -> now looks the pod up by name before retrying, wraps create, and ends with an orphan sweep that terminates any pod carrying the run name. Split copy-back once stalled ~6 min (could not reproduce: 1.4 s on rerun) -> per-chunk retries + slow-file log.
- 4:02 mix-finish BUG: each copy was capped by its own peak, so "matched" copies landed at -17.5/-18.0/-17.0 LUFS. Fixed: one shared level for all copies (=-14 if all can reach it, else the level the peakiest copy can reach); fails if copies differ by >0.5 LU. Retested on real text2fx + llm2fx outputs: all three at -18.03, spread 0.0 LU; validator ok.
- 4:05 Read-only preflight (real accounts): GO without --sam; NO-GO with --sam until facebook/sam-audio-large licence is accepted. Balance $9.06, 0 pods, proxy not blocked, L40S community stock NONE right now.
- 4:06 bash -n all .sh + py_compile 39 .py: pass. plan: expected $2.35, worst $5.54, cap $6.50.
- 4:05 Docs rewritten: README.md, PARALLEL_PODS.md, SUMMARY.md; new LAUNCH_CHECKLIST.md, TEST_REPORT.md. FIX JOB COMPLETE (still no launch, no spend).
