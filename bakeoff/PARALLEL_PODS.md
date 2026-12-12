# The 5 pods

All 5 start together, 3 s apart, and each finishes on its own. None shares a disk with another, so a dead pod costs only its own tools. Prices are from the read-only catalog check at 3:00 PM ET on Dec 9 (research/runpod_gpu_catalog_2026-12-09.json) and the preflight at about 4:03 PM ET. Stock changes by the minute.

**Cards for split, mix, listen-a and listen-b, tried in order, each with a price ceiling:**
RTX A6000 Community (48 GB) ≤ $0.40/h (now $0.33, LOW stock) → A40 Secure ≤ $0.62 (now $0.59) → RTX A6000 Secure ≤ $0.72 (now $0.69) → L40S Community ≤ $0.82 (now $0.79, stock NONE at 4:05 PM ET).

**Cards for r11 (needs 80 GB):** A100 80GB PCIe Community ≤ $1.25 (now $1.19, LOW, max 1) → A100-SXM4-80GB ≤ $1.45 (now $1.39, LOW). A third option, RTX PRO 6000 ≤ $1.75, is used only with `--allow-r11-pro6000`.

| Pod | Image | Disk + volume | Model files | Tools | Expected / deadline | Expected $ / worst $ |
|---|---|---|---|---|---|---|
| split | runpod/base 3.0.0 | 30 + 90 GB (120 with --sam) | ~9 GB (~33 with SAM) | BS-RoFormer, karaoke (on BS vocals), Mel-RoFormer, HTDemucs-4, SAM-Audio (only with --sam), Beat This!, SongFormer, loudness, librosa, Essentia, band energy, WhisperX, song map | 45 / 70 min | $0.30 / $1.00 |
| mix | runpod/base 3.0.0 | 30 + 100 GB | ~38 GB | Music Flamingo (writes the prompts for the mixers), HTDemucs-4 (stems for the mixers), MEGAMI, Text2FX, LLM2Fx (Mistral-7B), FxNorm, mix finish, loudness, librosa | 50 / 65 min | $0.33 / $0.93 |
| listen-a | runpod/base 3.0.0 | 30 + 70 GB | ~34 GB | AF-Next, Step-Audio 2 mini, loudness, librosa | 45 / 60 min | $0.30 / $0.86 |
| listen-b | runpod/base 3.0.0 | 30 + 55 GB | ~18 GB | MOSS-Music, loudness, librosa | 40 / 60 min | $0.27 / $0.86 |
| r11 | stepfun2025/vllm step-audio-2 (12.8 GB image) | 50 + 100 GB | ~67 GB | Step-Audio R1.1 served by vLLM inside the pod, loudness, librosa | 55 / 75 min | $1.15 / $1.89 |
| **Total** | | | | | | **$2.35 expected / $5.54 worst** |

"Worst" means every pod runs to its deadline (plus 3 min for self-terminate) on its most expensive allowed card. Hard spend cap: **$6.50**. The launcher also never lets the balance drop under **$2.00**; the balance was $9.06 at 4:05 PM ET.

Why loudness and librosa appear on every pod: they take seconds, and each listener needs the measurements for its structured prompt.

Run rules (pods/pods.json): poll every 20 s. A pod is killed if any of these happen:
- no first answer within 10 min;
- no progress for 10 min;
- a setup step is stuck past 15 min (or past its venv timeout);
- it hits its deadline;
- it reports FAILED.

The launcher terminates each pod and confirms it's gone. At the end it lists the account's pods and terminates any pod that still carries the run's name.
