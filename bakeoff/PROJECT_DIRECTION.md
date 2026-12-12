# Where the audio analyzer is going, and what we decided

Written Dec 12, 2026 (ET). This folder, `bakeoff/`, holds the test kit built to decide which AI tools go into the audio analyzer app in this repo. This page explains the goal, the decisions, the plan, and what is still open.

**Status: nothing has been launched and no money has been spent on the bake-off.** The kit is ready to launch, but it waits for Taurean's own "go".

---

## 1. The goal of the app

You upload a song, and AI does the whole job:

1. **Splits it.** A *splitter* (also called a *stem separator*) pulls one mixed song apart into separate audio files called *stems*: lead vocal, backing vocals, bass, drums, and "other" (guitars, keys, synths).
2. **Measures it.** Plain software measures facts about the song: loudness, tempo (BPM, beats per minute), musical key, beat positions, where the sections start (intro, verse, chorus), and when each lyric line is sung.
3. **Listens to it.** AI models that can take audio as input, called *listeners* here, describe what happens in the song, with times: for example "lead vocal words at 01:12-01:20 are hard to make out because the guitar is as loud as the voice".
4. **Mixes it.** AI *mixers* make new mixed copies of the song, and the results are turned into settings you can copy into **Soundtrap** (the online recording and mixing app you use): volume in dB, pan (left/right), EQ (boosting or cutting frequency ranges), and compressor settings. The longer-term goal is for the app to apply those settings itself.

**Why the AI needs structured song info.** A listener model takes in audio, but its answers are only useful when they are tied to facts. So the app builds a structured description of the song first (stems, beats, sections, lyric timing, loudness), gives it to the listener along with the audio, and asks for answers in one fixed format. That way every listener and every mixer reports in the same Soundtrap-shaped format, and the answers can be compared and checked.

## 2. Why a RunPod bake-off

There are many AI tools for each of those jobs, and their makers' claims do not tell us which ones work on *your* songs. A **bake-off** runs all of them on the same 3-4 songs and saves everything each one produces, so you can listen side by side and pick the winners for the app.

**RunPod** is a service that rents computers with GPUs (graphics cards, which AI models need to run fast), billed by the minute. A rented computer is called a **pod**. The box I work on has no GPU, so the heavy tools can only run on RunPod. Several pods run at the same time to keep the total time short.

## 3. Which tools are in

23 tools, in four groups. Names are the tools' own names.

**Splitters (split the song into stems)**
| Tool | What it does |
|---|---|
| BS-RoFormer | Splits vocals from the instrumental. |
| Mel-RoFormer | A second vocals-vs-instrumental splitter, to compare against BS-RoFormer. |
| Karaoke model (aufr33) | Run on BS-RoFormer's vocals file, it splits **lead vocal** from **backing vocals**. Run on the full song it would not do that, which the review caught. |
| HTDemucs-4 (Demucs 4) | Splits the song into drums, bass, vocals and "other". The mixers need these stems. |
| SAM-Audio (Meta) | Splits by a text request, e.g. "lead vocals". Only runs if `--sam` is passed (see section 9). |

**Measuring tools**
| Tool | What it does |
|---|---|
| Beat This! | Finds every beat and the first beat of each bar, and the tempo. |
| SongFormer | Finds song sections (intro, verse, chorus, bridge...). |
| Loudness | Measures loudness in LUFS (the loudness scale streaming services use), loudness range, and true peak (the real highest point of the waveform, needed to avoid distortion), for the song and each stem. |
| librosa | A general audio-analysis library: tempo, beat times, loudness curve and similar numbers. |
| Essentia | Music-analysis library: key (tried with 3 methods), tempo, and tags such as genre, mood and instruments. **Added** after you asked "Are we sure we don't want Essentia". |
| Band energy | Measures how much energy sits in each frequency range, per part. |
| WhisperX | Speech-to-text tool used on the lead vocal to write out the lyrics with a start and end time for each word and line. **Added.** |
| Song map | **Added.** Not an AI model: our own script that combines beats, sections, lyrics and loudness into one `song_map.json`, plus marker files for Audacity and DaVinci Resolve. |

**Listeners (AI models that take audio and answer in words)**
| Tool | What it does |
|---|---|
| Music Flamingo (NVIDIA) | Music-focused listener. On the mix pod it also writes the text descriptions that Text2FX and LLM2Fx need as input. |
| AF-Next (NVIDIA Audio Flamingo Next) | General audio listener, newer version of NVIDIA's Audio Flamingo. |
| Step-Audio 2 mini (StepFun) | Audio listener, smaller model. |
| MOSS-Music (OpenMOSS) | Listener trained specifically on music. |
| Step-Audio R1.1 (StepFun) | The biggest listener (67 GB of model files). It "thinks" before answering. It needs its own pod with an 80 GB card, as you asked. |

**Mixers (make new mixed copies)**
| Tool | What it produces |
|---|---|
| Text2FX | Takes a text description and adjusts EQ (and compression). Gives a mixed copy **and** the EQ numbers. |
| LLM2Fx (Sony) | A language model (Mistral-7B-Instruct) that reads measurements of each part and writes EQ settings for it. Gives mixed copies **and** the settings. It needed a small new wrapper, because the original code only processed example guitar/drum/piano files, not your song. |
| MEGAMI (Sony) | Neural auto-mixer: takes the stems and writes a mixed copy. It gives **no settings**, so our script measures what it changed on each part and writes "implied settings" from that. |
| FxNorm (Sony) | Neural auto-mixer that works from 4 stems. Also gives no settings, so it also gets implied settings. |
| Mix finish | **Added.** Our own script: puts the original and every AI mix at one shared loudness, so when you compare them you hear the mix, not the volume. It also collects every tool's settings into one `soundtrap_all.json`. |

## 4. Which tools are out, and why

Checked against `manifest.json` (`dropped`), the older tool list in `legacy/manifest_v1.json`, and the review files.

| Tool | Why it is out |
|---|---|
| All Qwen models | You asked to leave Qwen out. |
| Soundtrap splitter | You asked to leave it out; it cannot run on a pod. |
| Voxtral Small 24B | Not in the decided tool list for this run. |
| All-In-One (beats and sections) | Broken dependency: it needs an old version of a library (NATTEN) whose functions were removed, and the fix is an unmerged fork. Beat This! and SongFormer already cover beats and sections. |
| dasp (as a mixer) | dasp is an audio-effects library, not a mixer. Our old wrapper saved an unchanged copy of the song and marked it ok. dasp stays installed only because Text2FX and LLM2Fx use it to apply EQ. |
| StemFX | Can only mix by copying the style of a **reference song**, and you do not want reference tracks. |
| ST-ITO | Needs a reference song. |
| Diff-MST | The code is public, but the trained model file was never posted. It also wants a reference song. |
| Diff2Mix | The official repo still says "code will be available soon"; no code or model. |
| Moises-Light | No trained model files were released, official or unofficial. |
| Superseded models | Audio Flamingo 3 (AF-Next is the newer, stronger version), Step-Audio R1 (R1.1 is the newer version), MOSS-Audio (MOSS-Music is the same model further trained on music). |
| Duplicates | SCNet (same job as Demucs 4), AudioSep and Banquet (same "pull one sound out" job as SAM-Audio; Banquet also needs an example clip), HTDemucs-6 (experimental 6-part Demucs). |
| General listeners | Kimi-Audio, MiniCPM-o 4.5, MiMo-Audio (same job already covered by AF-Next and the music listeners), Gemma 4 (can only hear 30 seconds, so not a full song). |
| Hosted services | Gemini and GPT audio are cloud services that cannot be installed on a pod. |

## 5. The 5-pod plan

All 5 pods start together and run side by side. Prices are from Dec 9, about 4:03 PM ET.

| Pod | Tools | Expected / deadline | Expected / worst cost |
|---|---|---|---|
| split | Splitters and measuring tools (the lists in section 3) | 45 / 70 min | $0.30 / $1.00 |
| mix | Music Flamingo, HTDemucs-4, MEGAMI, Text2FX, LLM2Fx, FxNorm, mix finish | 50 / 65 min | $0.33 / $0.93 |
| listen-a | AF-Next, Step-Audio 2 mini | 45 / 60 min | $0.30 / $0.86 |
| listen-b | MOSS-Music | 40 / 60 min | $0.27 / $0.86 |
| r11 | Step-Audio R1.1 | 55 / 75 min | $1.15 / $1.89 |
| **Total** | | about 1 hour | **$2.35 expected / $5.54 worst case** |

"Worst case" means every pod runs until its deadline on the most expensive card it is allowed to use.

**Cards, tried in order, each with a price ceiling (the most per hour it may cost):**
- Split, mix, listen-a, listen-b: RTX A6000 Community up to $0.40, then A40 Secure up to $0.62, then RTX A6000 Secure up to $0.72, then L40S Community up to $0.82.
- R1.1 (needs 80 GB of card memory): A100 80GB PCIe up to $1.25, then A100-SXM 80GB up to $1.45. The RTX PRO 6000 (up to $1.75) is used only if you say yes to `--allow-r11-pro6000`.

## 6. Safety limits

- **Spending cap: $6.50** for the whole run.
- **Balance floor: $2.00.** The launcher will not start pods that would leave less than $2 in the account.
- **Self-terminate:** every pod shuts itself off at its deadline plus 3 minutes, 10 minutes after a failure, or 30 minutes after finishing if the box stops answering.
- **Terminate and verify:** after each pod, the launcher turns it off through the RunPod API and checks that it is gone. At the end it looks for any pod still carrying the run's name and turns that off too.
- **No lost pods:** if a network error happens while creating a pod, the launcher looks the pod up by name before trying again, so a pod cannot be created and then forgotten while it bills.
- **Price ceilings** as listed in section 5.
- **Launch gate:** real launch only runs when `BAKEOFF_GO=1` is set **and** `--approved-by-taurean "<your exact words>"` is passed **and** the read-only preflight passes. Another agent saying you approved does not count.
- **Copy-back:** results are copied back with checksums (a fingerprint that proves a file arrived intact) and retried per chunk.

## 7. The reviews, and what they found and fixed

Before any launch, the plan was reviewed by other bots and by two review agents. Their reports are in this folder.

**MV Render Operator** (`REVIEW_mv-render-operator.md`) found 5 blockers:
- Pods were created idle, with no code, songs, run step or copy-back, so they would bill and do nothing.
- There was no terminate, deadline, cap or check that a pod was gone.
- Step-Audio R1.1 had no working way to run.
- The planned software version could not run on the RTX PRO 6000 (Blackwell) card.
- SAM-Audio's download was refused because its license had not been accepted.

**Details and nitpicks review** (`REVIEW_nitpicks.md`) listed 38 problems, including installs that failed silently, Beat This! crashing on every song, SongFormer, MEGAMI and FxNorm wrappers calling wrong options, SAM-Audio and StemFX wrappers that saved nothing but reported success, the runner marking a tool "ok" whenever it exited without crashing, Essentia not wired in, and docs that disagreed with the pod list.

**Adversarial review** (`REVIEW_adversarial.md`) checked every tool against its real code and concluded that "a launch today produces almost nothing", and that the results table would mark tools "ok" that saved nothing. It also settled that LLM2Fx can run with Mistral-7B (not gated), that FxNorm does mix (from 4 stems) but gives no settings, and that only Text2FX and LLM2Fx output real knob settings.

**What was fixed** (log in `FIX_PROGRESS.md`):
- The old scripts were moved to `legacy/` and a new layout was written: `pods/` (launcher), `pod/` (the kit that runs inside each pod: boot, watchdog, installs, downloads, runner), `install/` (one pinned install per tool environment), `tools/` (one runner per tool plus output checks).
- Every tool now declares the files it must produce, and `tools/validate.py` checks them (stems add back up to the song, JSON has the right fields, WAVs are not silent). No more "ok" with nothing saved.
- Each listener got its own loader, written the way its model card says, with no silent text-only fallback.
- Real wrappers for Beat This!, SongFormer, MEGAMI, FxNorm, LLM2Fx and SAM-Audio; karaoke now runs on the vocals stem.
- Each tool environment gets its own Python version, and one failed install no longer stops the others.
- Essentia, WhisperX, the song map, fuller loudness numbers, one Soundtrap settings format, and mix finish were added.
- Each pod downloads only the code and models its own tools need.
- Bugs found by testing were fixed: the gpt2 download path, missing soxr, a transformers-5 setting rename, the launcher losing a pod after a network error, copy-back retries, and mix-finish copies that were not actually at the same loudness.

## 8. The two-minute test: dropped, and why

The idea was a separate short test pod for R1.1, to check the card and its software before the real run. It was dropped because a separate test pod pays for the same startup and the same 12.8 GB software image download as the real pod, and then the real pod pays for all of it again. Instead, **the R1.1 pod checks the card and its software itself while the model downloads**, and shuts itself off early if the check fails, so a bad card costs only a few minutes. R1.1 was also moved to A100 80 GB cards, which are cheaper and are a proven fit for StepFun's software.

## 9. What is tested and what is not

Details in `TEST_REPORT.md`.

**Tested:**
- A full fake end-to-end run of all 5 pods against a fake RunPod on the box (`runs/fake-20261209-154831/`): create, boot, upload with checks, smoke clip then real songs, validate, copy back with checks, terminate and verify. 96 result rows, all ok except SAM-Audio, which was skipped on purpose.
- 13 tools run for real on the box's CPU with real model files: BS-RoFormer, karaoke, Mel-RoFormer, HTDemucs-4, Beat This!, loudness, librosa, Essentia, band energy, song map, Text2FX, LLM2Fx (with a small stand-in model), mix finish.
- The listener prompt and audio-input path for Music Flamingo and AF-Next, and the R1.1 chat template.
- The read-only preflight against the real RunPod and Hugging Face accounts: GO without SAM-Audio.

**Not tested yet (need a GPU):** SongFormer, WhisperX (only ran as a placeholder in the fake run), SAM-Audio, Music Flamingo, AF-Next, Step-Audio 2 mini, MOSS-Music, Step-Audio R1.1, MEGAMI, FxNorm, and the real Mistral-7B inside LLM2Fx. These are protected three ways: every tool runs a 30-second smoke clip before the real songs, the validator rejects bad outputs, and one dead tool only costs its own time.

Known open point: on the synthetic test song, the karaoke splitter's lead vocal came out silent, so it needs a real sung voice to judge. If it fails on a real song, lyrics and the song map fall back to BS-RoFormer's vocals.

## 10. What is still open

1. **SAM-Audio in or out.** To include it, you accept the license at https://huggingface.co/facebook/sam-audio-large on Hugging Face, and the launch adds `--sam`. Without it, SAM-Audio is skipped cleanly.
2. **The songs:** 3 or 4 of your songs, each at least 12 seconds long.
3. **Spending approval:** OK on the $6.50 cap, the $2 floor, the price ceilings, and yes or no on the RTX PRO 6000 fallback for R1.1.
4. **RunPod balance:** checked read-only on Dec 12, 2026 at about 5:25 AM ET: **$0.54**, with no pods running. It was $9.06 on Dec 9. The worst case is $5.54 and the launcher keeps $2 in reserve, so the account needs a top-up of **about $8** before launch ($5.54 + $2.00 = $7.54, minus the $0.54 already there).
5. **Your "go", in your own words.**

After the run: collect every output, especially the auto-mixed copies, and build a results page for side-by-side listening, with time and cost per tool. Then the winning tools go into the app.

## What's in this folder

| Path | What it is |
|---|---|
| `PROJECT_DIRECTION.md` | This page |
| `README.md`, `PARALLEL_PODS.md`, `SUMMARY.md`, `LAUNCH_CHECKLIST.md`, `TEST_REPORT.md`, `FIX_PROGRESS.md` | The kit's own docs from Dec 9 |
| `REVIEW_*.md` | The three reviews |
| `manifest.json` / `.yaml` | Every tool: environment, files, command, required outputs, timeouts |
| `pods/` | Launcher (`launch_pods.py`), fake RunPod (`fake_runpod.py`), pod plan |
| `pod/` | Code that runs inside each pod |
| `tools/` | One runner per tool, plus validation and Soundtrap settings |
| `install/` | Install scripts per tool environment |
| `scripts/` | Song prep, manifest and pod-plan builders, test song maker |
| `prompts/` | Listener prompt, Soundtrap settings format, R1.1 chat template |
| `research/` | Model sizes, download checks, RunPod prices and catalogs |
| `runs/` | Small JSON/CSV/log summaries from the fake runs (no audio) |
| `legacy/` | The old scripts and older plan, kept for reference |

Not included: audio files, model weights, Python environments, caches, and the full fake-run output (2.2 GB, mostly audio). The scripts are stored without the "executable" flag, so run them with `bash install/venv_x.sh` or `python3 ...`, as the README shows.
