# Test report (Dec 9, 2026, ET)

Where things were tested:
- **CPU-real**: the real tool and real model files ran on this box's CPU (no GPU here), on test songs. The test songs are synthetic: s00 is 30 s, s01 is 48 s at 48 kHz, s02 is 40 s at 44.1 kHz.
- **Fake-pod**: the full launcher → pod → copy-back loop ran against a local fake RunPod. The real kit ran, with stubs standing in for the heavy tools.
- **Not run**: needs a GPU, or too big for the box. Only checked by reading the code and model cards, plus partial checks where noted.

## Whole-system checks
- `bash -n` on every .sh and `py_compile` on all 39 .py files: pass.
- Fake end-to-end run #2 (runs/fake-20261209-154831), all 5 pods: create → boot → upload with sha checks → smoke then real → validate → pull with sha checks → terminate, verified. 96 result rows, all ok except SAM-Audio, which was skipped on purpose because its licence was off. The real tools inside it were htdemucs, beat-this, loudness, librosa, essentia, band energy, song map and mix finish.
- Read-only preflight against the real RunPod and HF accounts: GO without --sam. With --sam it's NO-GO until the SAM licence is accepted. Proxy check passed, so the Cloudflare block isn't hit. Kit size: 85.9 KiB of the 128 KiB limit.
- Bugs the tests caught, all fixed:
  - the gpt2 download path;
  - missing soxr;
  - the transformers-5 dtype rename;
  - the launcher losing track of a pod after a network error (now looks it up by name, plus an orphan sweep at the end);
  - copy-back retries;
  - mix-finish copies that weren't actually matched to each other;
  - a fake-API env clash.

## Per tool
| Tool | Pod | Main outputs | Tested | Risk |
|---|---|---|---|---|
| BS-RoFormer | split | vocals.wav, instrumental.wav, stems.json (sum check) | CPU-real: 4m26s, stems add back to within −120 dB | Low |
| Karaoke (aufr33 model, run on BS vocals) | split | lead_vocal.wav, backing_vocals.wav | CPU-real: ran, but the lead came out silent on the synthetic voice, so the validator marked it invalid | **Medium**: needs a real voice. If it fails, lyrics and the song map fall back to BS vocals |
| Mel-RoFormer | split | vocals.wav, instrumental.wav | CPU-real: 1m29s, ok | Low |
| HTDemucs-4 | split + mix | drums/bass/other/vocals.wav | CPU-real and fake-pod. Stems sum to −20.8 dB. The gate is −10 dB and the figure is reported | Low |
| SAM-Audio | split (--sam) | lead_vocals, backing_vocals, bass, drums | Not run. The licence check is real (403 → clean skip) | **High**: gated licence, new install, ~24 GB |
| Beat This! | split | beats.json, beats.tsv | CPU-real: 96 beats / 25 downbeats, 120 BPM | Low |
| SongFormer | split | sections.json | Not run (CUDA hard-coded) | Medium |
| Loudness | all | loudness.json (LUFS, LRA, true peak, per stem) | CPU-real: −18.49 LUFS, LRA 4.68, TP −1.01 | Low |
| librosa | all | features.json | CPU-real | Low |
| Essentia | split | essentia.json (key by 3 profiles, tags) | CPU-real: 119.98 BPM, D major | Low |
| Band energy | split | band_energy.json | CPU-real | Low |
| WhisperX | split | lyrics.json, lyrics_lines.lrc | Fake-pod (stub) only | Medium |
| Song map | split | song_map.json, markers.csv, EDL, Audacity labels | CPU-real: 31 markers | Low |
| Music Flamingo | mix | listen.json, for_mixers.json (prompts for Text2FX and LLM2Fx) | Processor and prompt path CPU-real (1200 audio tokens per 30 s). Model not run | Medium |
| AF-Next | listen-a | listen.json | Processor path as above. Model not run | Medium |
| Step-Audio 2 mini | listen-a | listen.json | Not run | Medium |
| MOSS-Music | listen-b | listen.json | Not run | **High**: new install |
| Step-Audio R1.1 (vLLM) | r11 | listen.json | Chat template rendered and checked. GPU check serves a tiny model through vLLM first. Model not run | **High**: biggest model, 80 GB card, LOW stock |
| MEGAMI | mix | mix_megami.wav, per-stem settings | Not run (GPU) | **High** |
| Text2FX | mix | mix_text2fx_N.wav, settings_raw.json, soundtrap_settings.json | CPU-real: 10 steps, 2 min, valid | Medium: short runs give extreme settings (+13 dB EQ, ratio 17); pods run 300 steps |
| LLM2Fx | mix | stems_processed/, mix_llm2fx.wav, soundtrap_settings.json | CPU-real plumbing with a 0.5B stand-in: 2 of 4 parts got valid EQ; Mistral-7B itself not run | Medium |
| FxNorm | mix | mix_fxnorm.wav, implied settings | Not run (GPU-only) | **High** |
| Mix finish | mix | matched/*.wav (all at one shared loudness), compare.json/csv, soundtrap_all.json | CPU-real on the real Text2FX and LLM2Fx mixes: all copies at −18.03 LUFS, 0.0 LU apart | Low |

"Not run" tools are protected in three ways. Each runs on the 30 s smoke clip before the real songs, the validator rejects bad outputs, and a dead tool only costs its own time.
