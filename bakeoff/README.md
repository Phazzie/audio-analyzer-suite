# Audio bake-off kit (launch-ready, NOT launched)

Runs about 23 audio tools on Taurean's songs across 5 RunPod pods at once. Each pod is a rented GPU computer, billed by the minute. The tools are splitters, measuring tools, AI mixers and AI "listeners". The kit saves every output, including the auto-mixed copies and the settings to rebuild each mix in Soundtrap.

**Nothing here has been launched and no money has been spent.** `go` mode refuses to run unless all three of these hold: `BAKEOFF_GO=1` is set, `--approved-by-taurean` is passed, and the read-only preflight passes. Read the [LAUNCH_CHECKLIST.md](LAUNCH_CHECKLIST.md) first.

| File | What it is |
|---|---|
| [PARALLEL_PODS.md](PARALLEL_PODS.md) | The 5 pods: what runs where, cards, price ceilings, time, cost |
| [TEST_REPORT.md](TEST_REPORT.md) | What was tested, where, and what wasn't |
| [LAUNCH_CHECKLIST.md](LAUNCH_CHECKLIST.md) | Exact steps and what Taurean has to decide |
| [SUMMARY.md](SUMMARY.md) | One-page recap |
| FIX_PROGRESS.md | Running log of the fix work |
| manifest.json / .yaml | Every tool: environment, files it needs, command, the outputs that count as "ok", timeouts (built by scripts/build_manifest.py) |
| pods/pods.json / .yaml | Pod definitions and run rules: spend cap, timers (built by scripts/build_pods.py) |
| pods/launch_pods.py | Box-side launcher. Modes: `plan`, `preflight` (read-only), `fake` (local fake RunPod) and `go` (real, billed) |
| pods/fake_runpod.py | Fake RunPod API used for the end-to-end rehearsal |
| pod/ | The kit that ships inside each pod (boot, watchdog, setup lanes, downloads, input prep, runner, validator hooks) |
| tools/ | One runner script per tool plus validate.py |
| install/ | One pinned install recipe per Python environment ("venv" = a separate, isolated Python install) |
| scripts/prep_songs.py | Turns the songs into s01–s04 and makes s00, the loudest 30 s of song 1, used as a smoke clip |
| legacy/ | The old scripts, kept for reference and no longer used |

## Flow
```bash
/workspace/audio-bakeoff-cputest/venvs/lite/bin/python scripts/prep_songs.py song1.wav song2.wav song3.wav [song4.wav] --out staging   # s00..s04 + songs.json
python3 pods/launch_pods.py plan                       # prints pods, cards, time, money. No network calls.
python3 pods/launch_pods.py preflight --songs staging  # read-only: balance, stock vs ceilings, HF access, download URLs, proxy
python3 pods/launch_pods.py fake --songs staging       # full rehearsal against a fake RunPod on this box. No money.
BAKEOFF_GO=1 python3 pods/launch_pods.py go --songs staging --approved-by-taurean "<his exact words>" [--sam] [--allow-r11-pro6000]
```
Results land in `runs/<run-id>/<pod>/...`, along with `spend.log`, `summary.json` and `results_all.csv`.

## How a pod run works
1. The launcher tries the cards in order. It skips any card priced over its ceiling, and any card that would push the worst case over the $6.50 cap or leave the balance under $2.
2. The pod unpacks the kit from an environment variable and starts a small file server. It installs only the venvs its tools need, downloads pinned model files, and checks the GPU.
3. The songs are uploaded in 8 MB chunks. Their sha256 checksums (a fingerprint that proves the file arrived intact) are checked on the pod.
4. **Every tool runs the 30 s smoke clip first.** A tool that fails the smoke clip is not run on the real songs.
5. A tool counts as "ok" only when the outputs listed for it in the manifest exist and pass their checks: stems add back up to the song, JSON files have the right fields, WAVs aren't silent, and so on.
6. The results come back with checksums. Then the launcher terminates the pod and confirms it is gone. A watchdog on each pod also terminates it at its deadline, 10 min after a failure, or 30 min after it finishes if the box never answers.
