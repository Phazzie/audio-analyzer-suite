> **Update, Nov 23, 2026:** The recommended plan is now the nine Community pods with no shared volume. See [PARALLEL_PODS.md](PARALLEL_PODS.md). This page is the earlier two-pod Secure + volume plan, kept for comparison.

# Two-pod bake-off plan (plain English)

Prepared Sunday, Nov 22, 2026, America/New_York. Nothing was launched and no money was spent.

Taurean’s goal, in one sentence: upload a song, have the computer cut it into parts (lead voice vs backing voices, and the other instruments; a separate drums part is not needed), measure what’s going on, listen and comment, then mix — and come out with exact knob numbers for Soundtrap.

This plan uses two machines that share one network folder, so the big, expensive card is only on while the three largest listening models run.

**Important billing note:** official Runpod docs say a network folder (network volume) can be attached to **Secure Cloud** pods only, not the cheaper Community pods. So the prices below are Secure Cloud on-demand prices, pulled again from `api.runpod.io/graphql` at 10:38 AM ET today. The REST site `rest.runpod.io` still fails with a TLS error.

---

## 1. Tools that were called “unavailable” — what a hard recheck found

I went back to the paper, the official GitHub (and forks), Hugging Face (models, spaces, and datasets), author and lab pages, Papers with Code, demo pages, Colab, Zenodo, Google Drive / local paths in the code, and issues where people asked for the files.

### Text2FX — this one is real, and I missed it before

This is **not** a missing tool. It is an official, public project.

- Paper: [arXiv 2409.18847](https://arxiv.org/abs/2409.18847) (ICASSP 2025), Annie Chu, Patrick O’Reilly, Julia Barnett, Bryan Pardo.
- Official code: [github.com/anniejchu/text2fx](https://github.com/anniejchu/text2fx) (last update Nov 12, 2025).
- Demo page: [anniejchu.github.io/text2fx](https://anniejchu.github.io/text2fx/). Lab page: [Interactive Audio Lab](https://interactiveaudiolab.github.io/project/text2fx.html).
- Colab notebook: [demo.ipynb](https://colab.research.google.com/github/anniejchu/text2fx/blob/main/notebooks/demo.ipynb).

How it works, without jargon: you type a phrase like “warm” or “clear and upfront.” The tool already has a small official model (Microsoft CLAP 2023, **0.69 GB**) that understands both text and sound. It then **tries different tone-knob numbers** on your song, over and over, until the result better matches the phrase. It does **not** need its own trained “Text2FX” file. The official code uses the `msclap` package plus `dasp-pytorch` (a library that can apply those knobs in a way a computer can search over).

The first pass missed this because it looked under the wrong names (`csteinmetz1/Text2FX` and `adobe-research/Text2FX`, both 404). The official repo is `anniejchu/text2fx`.

**Path to running it:** official. Download the 0.69 GB CLAP file, install the official repo, run the included command. If we had not found the code, rebuilding it from the paper with the same two pieces (CLAP + dasp-pytorch) would have been a **small job** (about a day or two), because it is a short search loop, not a model you have to train. We do not need to rebuild it. It is on Pod A.

### Diff-MST — official code, but the saved model was never posted

- Paper: [arXiv 2407.08889](https://arxiv.org/abs/2407.08889). Official code: [github.com/sai-soum/Diff-MST](https://github.com/sai-soum/Diff-MST).
- The paper and the ISMIR 2024 page say code, **pre-trained models**, and listening examples are provided online.
- Project page: [sai-soum.github.io/projects/diffmst](https://sai-soum.github.io/projects/diffmst) (the same URL **with a trailing slash 404s**; without the slash it loads). It links to GitHub, the PDF, and videos. It does **not** link to a model file.
- GitHub has **no releases**. Issue [#27](https://github.com/sai-soum/Diff-MST/issues/27), opened Sep 6, 2024, asks for the saved model for academic use. It is still open. There are **zero replies** as of today (more than two years).
- The only file paths in the official scripts are on the authors’ own computers (`/Users/svanka/Downloads/b4naquji/checkpoints/epoch=191-step=626608.ckpt` and a Queen Mary cluster path with the same file name). That is not a download link.
- Also checked today: Hugging Face models/spaces/datasets (no relevant hit), Zenodo (no matching record), Papers with Code (that slug 404s), no public Google Drive or W&B file.

**Path to running it:** official code is there; public weights are not. Retraining it ourselves is a **large job**. The paper says about 190 million trainable parameters and 1.16 million training steps, and it needs licensed multi-track song collections. That is days to weeks on a GPU, and it still would not be their original saved model. Not something to do in this bake-off. It also wants a **reference song** (another finished mix to copy), which is not how Taurean likes to work. Marked on the lists as “needs rebuilding / retraining,” and skipped at run time unless a file appears.

### Diff2Mix — official repo exists, but it still says “code will be available soon”

- Paper: [arXiv 2608.05442](https://arxiv.org/abs/2608.05442) (ISMIR 2026), Yisu Zong, Jinjie Shi, Joshua Reiss.
- Project page: [zys711.github.io/Diff2Mix](https://zys711.github.io/Diff2Mix/) — listening examples only, no code button.
- Official GitHub: [github.com/zys711/Diff2Mix](https://github.com/zys711/Diff2Mix). The entire README is: “Code will be available soon.” Last push Aug 5, 2026 (the paper’s date). No training or run code, no releases, no issues, no model files. The repo today is the web page, the PDF, and the demo audio.
- Also checked today: other org names (AMAAI-Lab, QMUL, c4dm, etc.) 404; Hugging Face search empty; Zenodo 0 hits; Papers with Code has a page but no official code drop.

**Path to running it:** wait for the authors, or rebuild from the paper. A rebuild is a **large research job** (a generative model plus a mixing console, then training on licensed multi-track songs). Weeks, and it would not be their trained model. Not a bake-off task. Marked “needs official code,” skipped today. We can keep a clone of the placeholder repo so a later code drop is easy to notice.

### Moises-Light — still no trained files, official or unofficial

- Paper: [arXiv 2510.06785](https://arxiv.org/abs/2510.06785), Yun-Ning Hung, Igor Pereira, Filip Korzeniowski, Music AI / Moises, WASPAA 2025. The paper does not release official code or trained files.
- Company article: [Moises Research Innovations 2025](https://music.ai/blog/research/Moises-Research-Innovations-2025/) describes the work and does not offer a download.
- Official-looking GitHub names checked today and 404: `moises-ai/moises-light`, `MusicAI/moises-light`, `moises-ai/Moises-Light`.
- Unofficial architecture-only code: [github.com/crlandsc/moises-light](https://github.com/crlandsc/moises-light) (`pip install moises-light`). The README says the paper does not release code and this is an independent rewrite. Releases v0.1.1–v0.1.5 have **no model files**. Hugging Face search is empty. Papers with Code has a page. Zenodo has no relevant record.

**Path to running it:** we would have to **train it ourselves** on MUSDB-HQ and maybe MoisesDB (both need licenses). The large preset is only about 5.5 million parameters, so that is a **medium job** (hours to a couple of days), but the result would be our training, not the paper’s, and we already have working splitters. Not worth it here. Marked “needs training,” skipped at run time.

### Other things that still are not pod jobs

- **Gemini** and **GPT audio** are hosted cloud services. They cannot be installed on a pod. They could be called over the internet with an API key if you want that later; they are not part of these two pods.
- **JUCE** is desktop-app work, not a pod model.
- **Browser / Soundtrap automation** needs a logged-in browser. A headless pod is the wrong place for that. The bake-off should produce exact knob numbers; applying them in Soundtrap can be a later, local step.
- Qwen models stay excluded, as requested.

---

## 2. Download and install time, redone with real measurements

The earlier “1–3 hours to download ~400 GB” was too cautious, and it was not measured.

Today, on this box (not a Runpod datacenter), I timed two real Hugging Face downloads with the fast transfer path turned on (the current `hf` tool uses Xet high-performance mode; the older `hf_transfer` flag is deprecated):

| File | Size | Time | Speed | Notes |
|---|---|---|---|---|
| SongFormer `model.safetensors` | 2.755 GB | 14.81 s | **186 MB/s** (about 1.49 Gbps) | First timed run |
| Microsoft CLAP 2022 weights | 2.334 GB | 16.79 s | **139 MB/s** (about 1.11 Gbps) | Second run, isolated cache, so it was not a cache hit |

Size-weighted average on this box: about **165 MB/s**.

At that speed, **396.7 GB** of measured default files would take about **40 minutes**. Add time for many small files, git clones, and Google Drive (SCNet’s official files live there, and Drive is often slower): plan on **about 30–60 minutes** on a machine with a similar path to Hugging Face.

Runpod-specific numbers, from official docs and why they matter:

- A network volume’s typical write speed is officially **200–400 MB/s** (with a much higher peak). That alone puts 400 GB of writes in about **17–33 minutes**. If the internet path is faster than the disk, the folder is the limit — still not hours.
- This box already held 139–186 MB/s, which is in the same ballpark as that volume write rate.
- If you landed in a weak datacenter path (say only 50 MB/s), 400 GB would take about **2 hours**. That is the slow case, not the expected one.

**Honest expected download time for ~400 GB on a well-connected Secure pod, writing into a network volume: 30–60 minutes. Not three hours.**

Install time, rechecked: there are 25 isolated environments so tools don’t fight. Each one would be huge if it copied the full PyTorch wheel 25 times. The install scripts now share one cache on the volume and hard-link those files, so PyTorch is downloaded once. Expect **about 15–20 minutes** of install (maybe 10–15 if the cache is already warm). Do this on Pod A, including the three big-model environments, so Pod B does not install anything.

---

## 3. The two pods, at a glance

Both pods use one **Secure Cloud network volume** of about 500 GB (Runpod list price **$0.07 per GB per month**, so $35 if you kept 500 GB for a month; delete it when you are done).

**Pod A — cheap prep + almost every tool**

- Card: **A40, 48 GB**, Secure Cloud **$0.59/hr** (live GraphQL price today). Fallback if an A40 is not free: RTX A6000 48 GB at $0.69/hr, or RTX PRO 4500 32 GB at $0.72/hr (32 GB is tighter for a couple of mid-size listeners).
- What it does: download everything, install everything, run every splitter, every measurement tool, every mixer including Text2FX, and every listening model that fits in 48 GB.
- On the volume: about **397 GB** of model files (the three giants are stored here too, even though they run on Pod B) plus code and the shared install cache.
- Time: about **2.5–5.5 hours** on this card (download 30–60 min, install 15–20 min, then the actual song runs — the mid-size listeners are most of the run time).
- Cost at $0.59/hr: about **$1.50–$3.25**, plus a few dollars of storage if you only keep the folder a short time (or $35 if you leave 500 GB up for a month).

**Pod B — only the three largest listeners**

- Card: **RTX PRO 6000, 96 GB**, Secure Cloud **$2.69/hr** (live GraphQL price today). The Community price is $1.69/hr, but a network volume cannot attach there, so using Community would mean copying ~180 GB of big-model files over by hand. Secure is the straightforward path. (The API also listed a “MaxQ” 96 GB at $0.50 secure, which looks wrong or special-case. Do not count on it.)
- What it does: attach the same folder, then run Step-Audio-R1, Step-Audio-R1.1, and Voxtral, one at a time, on each song. No download, no install, if those were done on Pod A.
- Time: about **45–135 minutes** for 2–3 songs.
- Cost at $2.69/hr: about **$2.00–$6.05**.

**Combined expected spend for the GPU time itself: about $3.50–$9.30**, not counting the monthly storage line. That is why the expensive card stays off during download and install, and why most tools never touch it.

Scores below are 0–10 for **useful**, **unique / hard to replace**, and **necessary for Taurean’s goal**, with one line of reason. “How big” is the download size in GB and the estimated GPU memory when it runs on a full song (about 4 minutes), labeled estimated when it is not an official number.

---

## 4. Pod A — A40 48 GB, $0.59/hr

Job: fill the shared folder, install, and run everything except the three giant listeners.

### Split the song into parts

- **Karaoke splitter (Mel-Band RoFormer karaoke)** — Pulls the lead voice away from the backing, which is the “lead vs backing vocals” step. **0.913 GB.** GPU memory about 4–8 GB, estimated. Scores: useful 9, unique 8, necessary 9. This is the closest ready-made tool to “lead voice vs everyone else.”
- **Mel-Band RoFormer vocals** — Another strong “voice vs the rest” cut. **0.913 GB.** About 4–8 GB, estimated. Scores: 8 / 5 / 7. Very useful, but it overlaps the karaoke tool.
- **BS-RoFormer** — Cuts the song into voice and accompaniment with a well-known ready model. **0.639 GB.** About 4–8 GB, estimated. Scores: 8 / 5 / 7. Solid, not one-of-a-kind.
- **Demucs 4-part** — Cuts into voice, bass, drums, and “everything else.” **0.084 GB.** About 3–6 GB, estimated. Scores: 8 / 6 / 8. We can ignore the drums part and still use voice, bass, and the rest as instrument groups.
- **Demucs 6-part** — Like the 4-part tool, with a couple of extra instrument bins. **0.055 GB.** About 3–6 GB, estimated. Scores: 6 / 4 / 4. Nice to compare; not required, and a drums-focused extra split is not on the wish list.
- **SCNet** — Another “voice / bass / drums / other” cutter. Official files are on Google Drive; size not posted as a single number. About 4–10 GB, estimated. Scores: 6 / 3 / 3. Overlaps Demucs; awkward only because of Drive.
- **SAM-Audio large** — You can type what you want pulled out (for example “the lead voice” or “the guitar”). **14.861 GB.** About 18–24 GB, estimated. Scores: 8 / 8 / 6. Unusually flexible, and a gated model (you may have to accept terms on a fresh login). Fits this 48 GB card.
- **AudioSep** — Same idea as SAM, driven by a short text request. **3.617 GB** (two files hosted on a Hugging Face Space, not a normal model repo). About 6–10 GB, estimated. Scores: 7 / 7 / 5. Useful backup when you want “just the guitar.”
- **Banquet** — Pulls out a sound that matches a short example clip (about 10 seconds). **0.645 GB** (official Zenodo file). About 4–8 GB, estimated. Scores: 5 / 6 / 3. Unique, but the example-clip requirement makes it less natural for “upload one song.”
- **Moises-Light** — *Needs training; not run today.* No official or unofficial trained files found after the full recheck. Download size 0. Would be a small model (~5.5 million parameters) if we trained it. Scores: 2 / 2 / 1. We already have working splitters.

### Measure what’s going on

- **pyloudnorm** — Reports how loud the song is, as one number. **0 GB** (no model file). Under 1 GB of memory, CPU is enough. Scores: 8 / 6 / 8. This number maps cleanly to a simple Soundtrap level.
- **Band-mask (our small helper)** — Reports how much energy sits in low, mid, and high ranges, which is a starting point for tone knobs. **0 GB.** Under 1 GB, CPU. Scores: 7 / 6 / 7. Built for this exact “give me numbers” need.
- **Beat This!** — Finds beat times and a tempo. Files auto-download on first run (official size not posted as one number). About 2–4 GB, estimated. Scores: 6 / 4 / 5. Helpful for editing; not the mix itself.
- **All-In-One analyzer** — Tries to mark sections of the song (verse, chorus, and similar). First-run download, size not posted. About 4–8 GB, estimated. Fussy install. Scores: 6 / 5 / 4. Nice context, not required for knob numbers.
- **SongFormer** — Another song-structure listener. **2.964 GB**, plus some helper files the project fetches itself. About 6–12 GB, estimated. Scores: 6 / 5 / 4. Overlaps All-In-One.
- **librosa** — Basic length, tempo, and a rough loudness-style number. **0 GB.** Under 2 GB, CPU. Scores: 6 / 3 / 4. Overlaps the tools above; cheap to keep.
- **Essentia** — Same kind of basic measurements, different library. **0 GB.** Under 2 GB, CPU. Fussy install. Scores: 5 / 3 / 3. Lowest priority of the meters.

### Listen and comment (the ones that fit in 48 GB)

These write a plain-language report plus suggested numbers. They run **one at a time** on this card so they fit. Official “memory for a 4-minute song” figures were not published; peaks below are estimated.

- **Music Flamingo** — A music-specialized listener. **16.547 GB.** About 20–24 GB. Scores: 8 / 7 / 7. Built for music, fits easily, likely to give useful mix notes.
- **Audio Flamingo Next** — Same family, newer sibling. **16.546 GB.** About 20–24 GB. Scores: 8 / 6 / 6. Worth comparing with Music Flamingo; not a third copy of the same idea.
- **Audio Flamingo 3** — Earlier model in that family (download only one copy of the files; the repo lists them twice). **16.547 GB** unique. About 20–24 GB. Scores: 7 / 5 / 5. Useful comparison, less necessary if the two newer ones work.
- **MOSS-Music 8B** — Another music listener. **18.119 GB.** About 22–28 GB. Scores: 7 / 6 / 5. Worth a bake-off seat; not the only option.
- **MOSS-Audio 8B** — Sister model, more general sound. **18.118 GB.** About 22–28 GB. Scores: 6 / 5 / 4. Overlaps MOSS-Music for this job.
- **Step-Audio-2-mini** — Smaller model from the same lab as the giants. **17.884 GB.** About 22–28 GB. Awkward install (it pins an older software version, so it gets its own environment). Scores: 7 / 6 / 6. The cheap way to see if that lab’s style of report is any good before spending Pod B time.
- **Kimi-Audio** — Listener; we skip its optional 19 GB “speak the answer out loud” module. **19.532 GB** by default. About 24–32 GB. Scores: 6 / 5 / 4. Fine to include; not irreplaceable.
- **MiniCPM-o 4.5** — General listen-and-talk model. **20.034 GB.** About 24–32 GB. Scores: 6 / 5 / 4. Same story as Kimi.
- **MiMo-Audio** — Listener plus a required extra tokenizer file. **19.96 GB** together. About 24–32 GB. Scores: 6 / 5 / 4. Include for the comparison, not because it is the only one that can do the job.
- **Gemma 4 12B** — Listener with an official **30-second** audio limit. **23.952 GB.** About 28–34 GB for that short clip. Scores: 4 / 3 / 3. The 30-second cap hurts a full-song mix. Run it if we have time, but do not lean on it.

### Mix, and turn ideas into knob numbers

- **Text2FX (official)** — You give a phrase; it searches for tone-knob numbers that match. **0.69 GB** (Microsoft CLAP 2023). About 4–8 GB, estimated. Scores: **9 / 9 / 9.** This is the tool that most directly produces exact, editable settings from words, which is the heart of the Soundtrap goal. Official code, no extra trained “Text2FX” file.
- **StemFX** — Suggests and applies effects on each already-split part. **0.115 GB.** About 8–14 GB, estimated (it also runs a splitter). Scores: 7 / 7 / 6. Close to “settings on each part,” which Soundtrap can use.
- **MEGAMI** — Builds a mix and is meant to be controllable. **1.437 GB.** About 6–10 GB, estimated. Scores: 7 / 7 / 5. Strong automatic mixer to compare; may be less direct about Soundtrap knobs.
- **FxNorm** — Automatic mix from already-split parts. **0.020 GB** (tiny files already inside the official git repo). About 4–8 GB, estimated. Scores: 7 / 6 / 6. Useful automatic pass; older code.
- **dasp-pytorch** — A library that can *apply* exact knob numbers (volume, tone, evening-out). **0 GB.** About 2–4 GB, estimated. Scores: 6 / 7 / 6. Not a brain, but it is how suggested numbers become a real mixed file.
- **ST-ITO** — Tries to make your song sound like a **reference** (another finished song). First-run helper file, size not posted. About 4–8 GB, estimated. Scores: 4 / 5 / 2. Taurean does not want to work from a reference track, so this is optional only.
- **LLM2Fx** — A method that asks a language model for effect settings, then applies them. No single small model file; it needs a listener from this set sitting next to it. Memory depends on that listener. Scores: 7 / 8 / 5. Aligned with the goal, but awkward. Run it only after a listener is already working, using one of the Pod A models.
- **Diff-MST** — *Needs the missing official saved model (or a large retrain).* Official code only. Wants a reference song. Scores: 4 / 5 / 2. Skip unless the authors post the file.
- **Diff2Mix** — *Needs official code, which is still “coming soon.”* Scores: 3 / 5 / 1. Skip today.

### Pack the results

- **Checklist** — Turns the other tools’ reports into a simple click-through list. **0 GB.** Under 1 GB, CPU. Scores: 8 / 5 / 7. This is how a human (or a later Soundtrap step) actually uses the output.
- **Bounce** — Copies the useful audio and reports into one delivery folder. **0 GB.** Under 1 GB, CPU. Scores: 6 / 3 / 6. Boring and worth having.

**Pod A totals (measured model files it stores, including the three giants for Pod B): about 396.7 GB.** Run time on this card, after download and install, is mostly the ten mid-size listeners on 2–3 songs: plan on **about 1.5–4 hours of running**, plus **15–40 minutes** for the lighter tools, on top of the 30–60 + 15–20 minutes of prep. All at **$0.59/hr**.

---

## 5. Pod B — RTX PRO 6000 96 GB, $2.69/hr

Job: only the listeners that do not fit on the 48 GB card at full quality. Same folder already holds the files. No download, no install.

- **Step-Audio-R1** — The largest listener in the set. **66.988 GB** of files (66.974 GB of unique full-precision weights, measured). Estimated peak memory about **72–80 GB**. An 80 GB card is tight; 96 GB is comfortable. 8-bit / 4-bit would be about 40–48 GB and 22–30 GB peak, estimated, but that is **not official and not tested** on this custom code. Scores: 8 / 7 / 6. Worth running once to see if the extra size actually gives better mix advice. If a smaller listener is just as good, you may not need this again.
- **Step-Audio-R1.1** — Same listed size as R1 (**66.988 GB**). Treat it as a separate file until someone proves the bits are identical. Same memory picture. Scores: 7 / 5 / 4. Needed only to compare with R1. If they agree, you can drop one later.
- **Voxtral Small 24B** — The second-largest listener. **48.54 GB** unique (the public repo looks like 97 GB only if you download the same files twice; our script does not). Estimated peak about **54–64 GB** at full quality, about 32–40 GB at 8-bit and 18–28 GB at 4-bit, estimated and untested. Scores: 8 / 7 / 6. Strong full-song listener, and more likely than Step-Audio-R1 to work in a compressed mode later. Still belongs on the 96 GB card today.

**Pod B stored size already on the shared folder: about 182.5 GB of those three.** Added download on Pod B: **0.** Time: **45–135 minutes.** Cost: **about $2.00–$6.05.**

---

## 6. Not on either pod

- **Gemini** and **GPT audio** — hosted services, not installable here. Useful maybe (scores around 7 / 6 / 4) if you later want an API comparison, but that is a different test.
- **JUCE** and **browser / Soundtrap clicking** — later, on a normal computer, once the knob numbers exist.
- **All Qwen models** — excluded as requested.

---

## 7. What to do, in order, when you are ready to spend

1. Create a Secure Cloud network volume of about 500 GB in a datacenter that has both an A40 (or another 48 GB card) and a 96 GB RTX PRO 6000.
2. Start **Pod A** (A40, $0.59/hr). Run `./download_weights.sh` then `./install_all.sh`, then `python3 run_bakeoff.py --songs ... --skip step-r1 step-r11 voxtral`.
3. Stop Pod A. Start **Pod B** (96 GB, $2.69/hr) with the **same volume**. Run `python3 run_bakeoff.py --songs ... --only step-r1 step-r11 voxtral`.
4. Sync the `out/` folder off the pod (`scripts/sync_off_pod.sh`; optional Google Drive step if rclone is already set up).

Files updated in `/workspace/audio-bakeoff/` for this recheck: `manifest.json` (Text2FX is now a real, runnable tool; the other three have the exact findings and links), a new `mix-text2fx` install script and runner, shared install cache so 25 environments do not copy PyTorch 25 times, and this plan.

The short version of the apology for the last report: Text2FX was missed under the wrong author name, and the download estimate was not measured. Both are corrected here.
