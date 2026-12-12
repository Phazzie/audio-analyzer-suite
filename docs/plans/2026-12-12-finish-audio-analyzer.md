---
title: Finish the Audio Analyzer Suite - Plan
type: feat
date: 2026-12-12
artifact_contract: ce-unified-plan/v1
product_contract_source: ce-plan-bootstrap
execution: code
origin: PRD.md
---

# Finish the Audio Analyzer Suite - Plan

## Goal Capsule

- Objective: A producer can drop a local song into the CLI or the local dashboard and get a report whose loudness, key, tempo, chords, and section labels are honest about what was measured, without renting a GPU.
- Means: Run the deterministic analysis on the local CPU behind a plugin registry, and call a GPU only when a later unit asks for stems (KTD1, KTD3).
- Authority: This plan over the README's feature list. `PRD.md` remains the long-term product frame. Where this plan narrows a PRD phase, the deferral is explicit below.
- Execution profile: Move the existing DSP without changing its fixture results, then add measurements. Do not start from a new model stack.
- Stop conditions: Stop the local slice if a moved analyzer changes the C-major key result or the C-major triad name in `tests/test_smoke.py`. Stop the stem slice if the only way to return audio is base64 inside the RunPod JSON body.
- Finishes and ships: One implementer, on this repo, in the unit order below. The local slice (U1–U4) is the first shippable product. Stems (U5) ship only after that slice is green.

## Product Contract

### Summary

`Phazzie/audio-analyzer-suite` already decodes a local file and returns key, BPM, triad chords, heuristic sections, and RMS-style engineering numbers. That work lives in one RunPod handler and is sent to a CUDA image even though it never uses the GPU. The product people were aiming at is a local report they can trust, plus optional stems. This plan makes the local report real first, then adds one small stem model behind an explicit flag.

### Problem Frame

The September 11, 2026 drop (10:37 PM ET) and the PRD written the same night (11:13 PM ET) describe two different products. The code is a classical DSP script. The PRD asks for a plugin engine, ITU loudness, six-stem separation, MIDI, embeddings, and a mix critique, and it leaves the architecture undecided. The only later commit, on November 12, 2026 at 10:34 AM ET, added Depot CI and smoke tests. Nothing in the repo has been deployed, and nothing has iterated on the analysis since that first night.

A later Grok mixing-rig study (November 20–23, 2026) already picked CPU rulers for loudness (`pyloudnorm`) and treated BS-RoFormer as a voice-versus-rest splitter, not as a six-stem guitar-and-piano model. That study never landed in this repository. The GitHub description still promises stems. The handler still cannot return them, and the current upload path cannot carry the 150 MB files the PRD asks for.

### Key Decisions

- Hybrid local CPU, GPU only for stems. Governs R1, R2, R4, R8. The PRD's comparison already ranks this route highest for everyday DSP. The code today does the opposite: every request wakes a GPU worker to run librosa.
- Trust the report before adding models. Governs R3, R5. Section names and chord names stay, and each one carries how it was produced. A heuristic labeled as a measurement is the failure the current README has.
- First stem model is four-part Demucs, not the PRD's BS-RoFormer six-stem line. Governs R8. The November research treats Demucs 4 as the small, fast vocal/bass/drums/other split, and BS-RoFormer as voice versus accompaniment.

### Requirements

**Ingestion**

- R1. The CLI and the dashboard accept `.mp3`, `.wav`, `.flac`, `.aiff`, and `.ogg` from a local path or a browser file, up to 150 MB, and reject anything larger with the size in the error.
- R2. The default analysis path reads the file on the machine running the client. It does not require `RUNPOD_API_KEY`, `RUNPOD_ENDPOINT_ID`, or a network call.

**Report honesty**

- R3. The report keeps the current top-level groups `metadata`, `musical_analysis`, `structure_analysis`, and `audio_engineering`, including the existing key, BPM, chord, section, RMS, peak, centroid, and rolloff fields.
- R4. `audio_engineering` gains integrated LUFS and a true-peak figure from an ITU-R BS.1770 implementation (`pyloudnorm`), plus energy for sub-bass, bass, low-mid, mid, presence, and brilliance.
- R5. Chord entries include a confidence, and a segment below that confidence is `N/C` rather than a forced triad. Section entries include `label_method` so a position-and-energy guess is not presented as a trained segmenter. The existing section label strings stay.

**Plugin engine**

- R6. Every analyzer is a `BaseAnalyzer` discovered from `plugins/`. Adding one is a new file in that directory. The runner does not grow a branch per analyzer.
- R7. A plugin that raises is recorded on that plugin's result and the rest of the run still returns. The process exits 0 when at least one plugin succeeded, and non-zero when every plugin failed or the file never decoded.

**Optional GPU**

- R8. Stem separation runs only when the caller asks for it. The first model is a four-stem Demucs checkpoint (vocals, drums, bass, other). The worker receives a local path or an `https` URL. It refuses non-https URLs and hosts that resolve to loopback, link-local, or private addresses. It does not receive the song as base64 when the encoded JSON would exceed RunPod's documented limits (10 MB on `/run`, 20 MB on `/runsync`, as of the operation reference last modified November 16, 2026).
- R9. Stem audio comes back as files the caller can download. The JSON body carries paths or URLs, not the wav bytes.

**Clients**

- R10. `client/analyze.py` defaults to the local runner, prints the same style of report it prints today, and can write `--output` JSON. A cloud flag is absent until U5.
- R11. `client/web_app.py` analyzes through the local runner. The page does not embed a RunPod API key. The RunPod key and endpoint fields leave the default screen.

### Actors

- A1. Producer or engineer, on their own computer, with a song file and no GPU.
- A2. The same person, later, choosing a stem run and paying for GPU seconds only for that run.

### Key Flows

- F1. Local report
  - Trigger: A1 passes a local audio path to the CLI, or drops a file on the dashboard.
  - Actors: A1
  - Steps: Validate size and extension. Discover plugins. Run each local plugin. Assemble the report. Show it and, when asked, write JSON.
  - Outcome: A report matching R3–R5, with no RunPod call.
  - Covered by: R1, R2, R3, R4, R5, R6, R10, R11
- F2. One plugin fails
  - Trigger: A plugin raises while others are still pending.
  - Actors: A1
  - Steps: Catch the error on that plugin. Continue the registry order. Return successes plus the failed plugin's error record.
  - Outcome: Exit 0 when at least one plugin succeeded. Exit non-zero when every plugin failed or the file never decoded. The failed name is visible in both cases.
  - Covered by: R7
- F3. Stem request
  - Trigger: A2 passes an explicit stem flag after U5.
  - Actors: A2
  - Steps: Run F1 locally. If the file fits the sync payload, it may go inline. Otherwise the client refuses inline upload and requires a URL or a pod-local path. The worker writes four wavs and returns their locations.
  - Outcome: Four stem files, plus the local report. No stem bytes in the JSON result.
  - Covered by: R8, R9

### Acceptance Examples

- AE1. Local mp3, no credentials
  - Covers: R2, R10
  - Given: No `RUNPOD_API_KEY` and no `RUNPOD_ENDPOINT_ID` in the environment.
  - When: `python client/analyze.py` is given a 1 MB `.mp3`.
  - Then: The command exits 0 and the JSON contains `musical_analysis.key` and `audio_engineering` LUFS. No RunPod client is constructed.
- AE2. Oversized file
  - Covers: R1
  - Given: A file whose size is 151 MB.
  - When: The CLI or dashboard submits it.
  - Then: The run stops before decode, and the error states the 150 MB cap and the actual size.
- AE3. Weak chord
  - Covers: R5
  - Given: A chroma segment whose best triad score is under the plugin threshold.
  - When: Chord detection runs.
  - Then: That segment's chord is `N/C` and the entry includes the score.
- AE4. Broken plugin
  - Covers: R7
  - Given: A plugin in `plugins/` whose `run` raises `RuntimeError`.
  - When: The runner executes the directory.
  - Then: The other plugins' fields are present, the broken plugin's name and error type are present, and the process does not crash.
- AE5. Existing fixtures hold
  - Covers: R3
  - Given: The C-major profile and the C-major chroma fixture already in `tests/test_smoke.py`.
  - When: Those tests run after the move.
  - Then: The key is still `C Major` and the triad name is still `C`.

### Success Criteria

- A song under 150 MB produces a local JSON report with LUFS and true peak without a network call.
- `python -m unittest discover -s tests -v` passes, including the existing handler smoke cases and the new plugin cases.
- The README no longer claims stem downloads, a deployed endpoint, or mastering meters the code does not compute.

### Scope Boundaries

In this plan:

- Local plugin registry and the DSP that already lives in `server/handler.py`.
- LUFS, true peak, and six-band energy.
- Chord confidence and an explicit heuristic mark on sections.
- CLI and dashboard switched to the local runner.
- One later stem unit, four-stem Demucs, file or URL in and files out.

### Deferred to Follow-Up Work

- Six-stem guitar and piano isolation, RoFormer karaoke, and SAM-Audio named-source pulls. The November mixing rig treats these as separate tools from Demucs 4.
- SongFormer or all-in-one as a replacement for the heuristic section labels. Until then, R5 marks the labels as heuristic.
- Audio-to-MIDI (Basic Pitch or otherwise), full-song embeddings, and a listening-model mix critique.
- Batch folders, Markdown export, and a multi-track stem player with solo and mute. The stem player waits on U5's files.
- Architecture C, a persistent studio pod left on for a session.
- Rebuilding `server/Dockerfile` around a smaller base image. The CUDA base stays until a stem worker needs it. Local installs do not pull `torch`.

### Outside this product's identity

- The eight-pod mixing bake-off, Soundtrap knob export, and automatic remixing. That work lives in the November Grok mixing-rig notes, not in this repository's job.
- Hosting a public multi-tenant API.

### Outstanding Questions

- Q1. Deferred, not blocking U1–U4: whether the stem unit runs on RunPod Serverless with a URL input, or on an on-demand pod whose disk already holds the file. U5 picks the one that can return four wavs without putting them in the JSON body. Both satisfy R8 and R9.
- Q2. Deferred: the numeric chord-confidence cutoff. U2 sets it from the C-major fixture (must still name `C`) and from a near-silent segment (must name `N/C`). The exact constant is an implementation choice inside that constraint.

### Assumptions

- Option B in `PRD.md` is the route this plan implements. Options A and C stay documented there and are not built.
- `pyloudnorm` is the LUFS implementation. A different BS.1770 library is acceptable only if AE1's LUFS field is still a single integrated number plus a true peak.
- The existing smoke tests are the characterization suite. Their expected key and chord strings are the contract for the move.
- No RunPod endpoint is assumed to exist. The repo has no endpoint id, and this plan does not create one for the local slice.

### Sources

- `PRD.md` sections 3–9, especially the unanswered architecture checklist in section 9 and the plugin sketches in section 7.
- `server/handler.py` for the live key, chord, structure, and RMS behavior.
- `client/analyze.py` and `client/web_app.py` for the RunPod-only clients. The dashboard interpolates the API key into the HTML.
- `tests/test_smoke.py` for the C-major fixtures and the generated-tone handler case.
- `docs/origin-ci.md` for the locked install and the note that plugin work in the PRD is not implemented.
- RunPod operation reference, payload limits for `/run` and `/runsync`: https://docs.runpod.io/serverless/endpoints/operation-reference
- November 2026 Grok canvases "AI Mixing Rig Configurator" and "Bake-off Picks" for the Demucs-versus-RoFormer split and for `pyloudnorm` as the CPU loudness ruler. Those canvases are not in this repo.

## Planning Contract

### Key Technical Decisions

- KTD1. Local runner is the default. `server/handler.py` becomes a thin caller of the same runner for a future cloud job, not a second copy of the DSP. The CUDA packages in `server/requirements.txt` stay listed for the image and stay out of `requirements/ci.in`, which already omits `torch` and `torchaudio`.
- KTD2. Plugin discovery follows the shape already sketched in `PRD.md` section 7: a base type, a directory scan, and instances keyed by `name`. Dependencies are an ordered list of plugin names. The first slice has an empty dependency list for every plugin. The runner still topologically sorts, so U5 can declare "stems depend on nothing local" without a new loader.
- KTD3. Report compatibility is additive. New loudness and confidence fields are added. Existing keys and the chord string `C` for a major triad stay. Section labels stay the current strings (`Intro`, `Outro`, `Chorus / Drop`, `Bridge / Breakdown`, `Verse`).
- KTD4. Stem bytes never ride the job JSON in either direction when they would cross the documented 10 MB or 20 MB payload caps. A local path is for a worker that can see the file. A URL is for serverless. Base64 remains only for a file whose encoded job body is under the cap, and U5 tests that refusal.
- KTD5. The dashboard's `/api/analyze` runs in-process. It stops reading `api_key` and `endpoint_id` from the browser on the default path. Leaving those fields on the page would keep shipping the key into the HTML, which `get_default_api_key` does today.

### High-Level Technical Design

Directional sketch, not implementation code. The local path is the one A1 hits. The GPU path exists only after U5 and only when a stem flag is set.

```mermaid
flowchart TB
  cli[CLI or dashboard] --> validate[Size and extension check]
  validate --> registry[Plugin registry]
  registry --> local[Local CPU plugins]
  local --> report[JSON report]
  registry -->|stem flag, U5 only| gate{Payload fits inline?}
  gate -->|no| urlPath[URL or pod-local path]
  gate -->|yes| small[Small inline body allowed]
  urlPath --> gpu[Demucs 4 worker]
  small --> gpu
  gpu --> files[Four wav locations]
  files --> report
```

Plugin result shape, directional: each plugin returns its own dict. The runner merges successful dicts into the report groups the dashboard already reads. A failure becomes `{name, error_type, message}` in a `plugin_errors` list and does not erase the other groups.

### Sequencing

U1 moves code and keeps fixture results. U2 adds fields and the `N/C` rule. U3 points both clients at the local runner. U4 is the test hardening that the earlier units must already satisfy; it is listed separately so the isolation case and the size cap have a home. U5 is the stem slice and does not start until U1–U4 are green. U3 depends on U1. U2 depends on U1. U4 depends on U1–U3. U5 depends on U4.

### Risks and Dependencies

- librosa's beat tracker on a one-second sine is not a musical BPM. AE5 locks key and chord strings, not that sine's BPM. Do not "fix" BPM inside U1.
- `pyloudnorm` needs a sample rate the meter supports. The handler currently loads at 22050 Hz. If the meter rejects that rate, resample for the meter only and keep `metadata.sample_rate` as the decoded rate the rest of the report used. Record the meter rate beside the LUFS value.
- Demucs weights are a download, not a repo blob. U5 documents the checkpoint and fails with a clear missing-weight error. It does not commit weights.
- `client/web_app.py` currently has no request-size guard. A 150 MB upload decoded as a data URL will be larger in memory. The size check happens on the byte length before analysis.
- CI installs `requirements/ci.lock` with hashes. Any new local dependency (`pyloudnorm`) is added to `requirements/ci.in` and the lock is regenerated the way `docs/origin-ci.md` describes. `torch` stays out of that lock.

## Implementation Units

### U1. Move the current DSP behind a local plugin registry

- Goal: The analysis functions in `server/handler.py` run as discovered plugins on a local file, with the same key and chord fixture results.
- Requirements: R3, R6
- Files: `core/plugin_interface.py`, `core/registry.py`, `core/runner.py`, `plugins/`, `server/handler.py`, `client/requirements.txt`, `tests/test_smoke.py`
- Approach: Extract `estimate_key`, `detect_chords`, `analyze_structure`, and the engineering block into plugins that subclass the base type. The handler calls the runner so there is one implementation. Put `numpy`, `scipy`, `soundfile`, and `librosa` in `client/requirements.txt`, because the CLI and the dashboard import the runner in-process. Leave `torch` and `torchaudio` only on `server/requirements.txt`. `requirements/ci.in` already lists the DSP libraries, so the lock does not need a regeneration for this move. Execution note: characterization first. Run the existing smoke tests before the move, then again after, and treat a changed `C Major` or `C` triad as a failed move rather than a new expected value.
- Test scenarios:
  - Happy path: the C-major profile still yields key `C Major` with confidence above 0.9, and the C-major chroma fixture still yields chord `C`.
  - Happy path: a generated one-second 440 Hz wav still returns `status` success, sample rate 22050, and a non-empty section list.
  - Edge: an empty `plugins/` directory returns a structured error naming the directory, and does not raise an uncaught import error.
  - Error: a payload with no audio still returns the current missing-audio error from the handler.
  - Integration: `server/handler.py` and a direct runner call on the same wav produce the same key, BPM, and first chord name.
- Verification: `python -m unittest discover -s tests -v` and `python -m compileall -q client server core plugins`.

### U2. Add honest loudness, band energy, and confidence

- Goal: The report gains LUFS, true peak, band energy, chord confidence, and a heuristic mark on sections, without renaming current fields.
- Requirements: R4, R5
- Files: `plugins/`, `requirements/ci.in`, `requirements/ci.lock`, `server/requirements.txt`, `client/requirements.txt`, `tests/test_smoke.py`
- Approach: A loudness plugin uses `pyloudnorm` on the decoded samples. A band-energy plugin uses the existing spectral tools in librosa and reports the six bands named in R4. The chord plugin keeps its triad templates, adds the score, and emits `N/C` under the cutoff from Q2. Structure labels are unchanged and gain `label_method` of `heuristic`.
- Test scenarios:
  - Happy path: the generated sine report includes `integrated_lufs`, `true_peak_dbtp`, and six band energies. LUFS is a finite number, not null.
  - Happy path: the C-major chroma fixture still names `C`, and the entry includes a numeric confidence.
  - Edge: a near-silent buffer yields chord `N/C`.
  - Edge: a section list on the generated tone has `label_method` `heuristic` on every section and still uses only the current label strings.
  - Error: if the meter rejects 22050 Hz, the plugin resamples for the meter and still returns a finite LUFS, and `metadata.sample_rate` stays 22050.
- Verification: `python -m unittest discover -s tests -v`. Regenerate `requirements/ci.lock` per `docs/origin-ci.md` when `pyloudnorm` is added.

### U3. Point the CLI and the dashboard at the local runner

- Goal: Both clients produce a report with no RunPod credentials, and the dashboard stops embedding an API key.
- Requirements: R1, R2, R10, R11
- Files: `client/analyze.py`, `client/web_app.py`, `tests/test_smoke.py`
- Approach: The CLI calls the runner on the local path. `--output` and the rich tables stay. The dashboard `POST /api/analyze` accepts the file's base64 or raw body, checks size, calls the runner, and returns JSON. Remove the default-key interpolation. RunPod fields are not on the default page.
- Test scenarios:
  - Happy path: with `RUNPOD_API_KEY` unset, the CLI's analysis function returns a report for the generated wav. The test does not import `runpod` as a requirement for that path.
  - Happy path: the dashboard HTML contains the analyzer title and `/api/analyze`, and it does not contain `__DEFAULT_KEY__` replacement of a live key. `get_default_api_key` is not called while rendering the default page.
  - Edge: a 151 MB claimed size is rejected with the cap and the actual size, and the runner is not called.
  - Error: a missing file path exits non-zero with the path in the message, matching today's file-not-found behavior.
  - Integration: the dashboard POST handler, given the generated wav bytes, returns JSON that includes `musical_analysis.bpm` and `audio_engineering.integrated_lufs`.
- Verification: `python -m unittest discover -s tests -v`. `python client/analyze.py --help` and `python client/web_app.py --help` exit 0.

### U4. Lock isolation and the size cap in tests

- Goal: Plugin failure and the 150 MB cap are tested behaviors, not comments.
- Requirements: R1, R7
- Files: `tests/test_smoke.py`, `core/runner.py`
- Approach: Add a fixture plugin under the test tree, or write one into a temporary directory, that raises. Point the registry at that directory plus a copy of a known-good plugin. Assert the good plugin's output survives. This unit does not add product behavior beyond what U1–U3 specified. It exists so those cases cannot regress quietly.
- Test scenarios:
  - Happy path: two plugins, both succeeding, merge into one report.
  - Error: one plugin raises `RuntimeError` and the sibling plugin's key field is still in the report, with `plugin_errors` naming the raiser.
  - Edge: a zero-byte file fails in decode and returns `status` error without a traceback on stdout.
  - Integration: the handler's empty-payload message still mentions `audio_base64`, so existing callers see the same missing-input error.
- Verification: `python -m unittest discover -s tests -v`.

### U5. Optional four-stem Demucs, files in and files out

- Goal: An explicit stem request produces four wav locations and does not put stem audio in the JSON body.
- Requirements: R8, R9
- Files: `plugins/`, `server/handler.py`, `client/analyze.py`, `docs/PLUGINS.md`, `tests/test_smoke.py`
- Approach: A stem plugin declares `execution_target` of `cloud_gpu` and is skipped unless the caller passes the stem flag. Local runs stay GPU-free and never fetch a URL. The cloud path accepts a filesystem path when the worker can read it, or an `https` URL otherwise. Reject non-https URLs, and reject hosts that resolve to loopback, link-local, or private addresses, so the worker is not an open fetcher. If the caller tries to inline a file whose base64 job body would exceed 20 MB, the client returns an error that names the limit and tells them to pass a URL. The worker writes `vocals.wav`, `drums.wav`, `bass.wav`, and `other.wav` to a job directory and returns those paths or URLs. Missing weights produce a plugin error under R7, not a crash of the local report. Do not download weights in CI.
- Test scenarios:
  - Happy path: with the stem flag off, the local report is unchanged and no stem plugin calls a network or imports a GPU library. The test asserts the import did not happen by running without `torch` installed, which is already how CI is locked.
  - Happy path: a fake stem plugin that writes four tiny wavs into a temp directory returns four paths, and the JSON dump of the result does not contain those wav bytes.
  - Edge: a 16 MB file refused for inline upload returns an error naming 20 MB. The test uses a byte-length check, not a live RunPod call.
  - Error: stem flag on and weights missing yields a local report that still has key and BPM, plus a `plugin_errors` entry for the stem plugin.
  - Error: an `audio_url` of `http://127.0.0.1/` or a non-https URL is refused before any socket open, with the reason in the error.
  - Integration: a test double of the downloader records the URL it would fetch and is given only an `https` URL on a public host literal the test supplies. Do not call the public internet.
- Verification: `python -m unittest discover -s tests -v` with no `torch` and no network. A manual GPU run is out of CI, noted in `docs/origin-ci.md` the same way the Docker image already is.

## Verification Contract

| Check | Command | Applies to |
| --- | --- | --- |
| Unit and smoke tests | `python -m unittest discover -s tests -v` | U1–U5 |
| Compile | `python -m compileall -q client server core plugins` | U1–U5 |
| AI review script | `node --test scripts/ai-review.test.mjs` | Any unit that touches `scripts/` — none of them should |
| Client help | `python client/analyze.py --help` and `python client/web_app.py --help` | U3 |
| Locked deps | `pip install --require-hashes -r requirements/ci.lock` after regenerating the lock | U2 |
| Live GPU | Not a CI command. Manual, with weights present | U5 only, outside Depot |

Depot `verify` in `.depot/workflows/ci.yml` already runs the unittest discovery and the Node checks. Keep that job green without `torch` and without `RUNPOD_API_KEY`.

## Definition of Done

- U1–U4: A local song produces the report in AE1, the existing C-major tests still pass, a failing plugin does not drop the other results, and the dashboard HTML does not contain an API key.
- U5: Stem audio is four files or URLs. An oversized inline upload is refused. A missing-weight stem run still returns the local report.
- README matches what the code does at the slice that shipped. If U5 has not shipped, the README does not mention stem downloads as available. The GitHub repo description is a manual follow-up, not a code change: it currently promises stems.
- `docs/PLUGINS.md` shows one example plugin file and the discovery directory. It is written in U5, or in U1 if the stem unit slips, so the registry is not undocumented.
- Abandoned experiments, unused model checkpoints, and a second copy of the DSP are not left in the tree.
- `python -m unittest discover -s tests -v` is green on the locked CI dependencies.
