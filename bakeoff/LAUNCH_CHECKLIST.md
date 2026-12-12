# Launch checklist

## What Taurean decides (nothing launches without his own words)
1. **Go or no go.** Agent relays don't count. The launcher needs his exact words passed as `--approved-by-taurean "..."`.
2. **Spend cap.** Default $6.50 for the whole run. Expected about $2.35; worst case about $5.54. The balance was $9.06 at 4:05 PM ET Dec 9, and the launcher keeps at least $2.00 in the account.
3. **Price ceilings** (per hour): A6000 Community $0.40, A40 Secure $0.62, A6000 Secure $0.72, L40S Community $0.82; for R1.1, A100 PCIe $1.25 and A100-SXM $1.45. Raise or lower them in scripts/build_pods.py.
4. **R1.1 on RTX PRO 6000** (up to $1.75/h) if both A100s are out of stock: yes or no (`--allow-r11-pro6000`).
5. **SAM-Audio: in or out.** To include it:
   - sign in to Hugging Face with the account that owns the HF token;
   - accept the licence at https://huggingface.co/facebook/sam-audio-large (approval is manual on Meta's side and may take time);
   - pass `--sam`.

   https://huggingface.co/facebook/pe-av-large is also used, but it isn't gated. Without `--sam`, SAM-Audio is skipped cleanly.
6. **Which 3–4 songs.** Song files go through `scripts/prep_songs.py`. Each must be at least 12 s.

## Steps
1. `prep_songs.py <songs> --out staging`
2. `launch_pods.py preflight --songs staging [--sam]` must print GO.
3. Optional: `launch_pods.py fake --songs staging` (free, about 12 min).
4. `BAKEOFF_GO=1 launch_pods.py go --songs staging --approved-by-taurean "<his words>" [--sam] [--allow-r11-pro6000]`
5. Watch `runs/<id>/launcher.log`. When it ends, check `summary.json` (every pod should say verified), `spend.log` and `results_all.csv`.
6. If the launcher dies or this box restarts, open the RunPod console. Pods named `bakeoff-<run-id>-*` also terminate themselves at their deadline plus 3 min.

## Soundtrap
For each song, `mix/<song>/mix-finish/matched/` has the original plus every AI mix, all at one shared loudness, so you're comparing mixes and not volume. `soundtrap_all.json` and each tool's `soundtrap_settings.json` list per-track volume, Visual EQ bands (80 / 250 / 1k / 4k / 10k Hz) and compressor values to copy by hand. The stems are in `split/<song>/...` and `mix/<song>/htdemucs-4/`.
