#!/usr/bin/env python3
"""Single source of truth for the bake-off: writes manifest.json and manifest.yaml (same content).
Run: python3 scripts/build_manifest.py   (no third-party packages needed; YAML is written by a tiny emitter)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REL = "https://github.com/nomadkaraoke/python-audio-separator/releases/download/model-configs/"
ESS = "https://essentia.upf.edu/models/"
COMMON = ["--pod-out", "{pod_out}", "--model-root", "{model_root}", "--code-root", "{code_root}", "--smoke", "{smoke}"]
SONG = ["--song", "{song}", "--song-id", "{song_id}", "--out", "{out}"] + COMMON
BATCH = ["--songs-file", "{songs_file}"] + COMMON

venvs = {
    "lite": {"script": "install/venv_lite.sh", "python": "3.11", "timeout_s": 900},
    "split": {"script": "install/venv_split.sh", "python": "3.11", "timeout_s": 1200},
    "demucs": {"script": "install/venv_demucs.sh", "python": "3.11", "timeout_s": 1200},
    "beat": {"script": "install/venv_beat.sh", "python": "3.11", "timeout_s": 1200, "code": ["beat_this"]},
    "essentia": {"script": "install/venv_essentia.sh", "python": "3.11", "timeout_s": 900},
    "whisperx": {"script": "install/venv_whisperx.sh", "python": "3.11", "timeout_s": 1500},
    "songformer": {"script": "install/venv_songformer.sh", "python": "3.10", "timeout_s": 1500, "code": ["SongFormer"]},
    "sam": {"script": "install/venv_sam.sh", "python": "3.11", "timeout_s": 1500, "code": ["sam-audio"], "optional_env": "SAM_ENABLED"},
    "nvidia": {"script": "install/venv_nvidia.sh", "python": "3.11", "timeout_s": 1500},
    "step2": {"script": "install/venv_step2.sh", "python": "3.11", "timeout_s": 1500, "code": ["Step-Audio2"]},
    "moss": {"script": "install/venv_moss.sh", "python": "3.12", "timeout_s": 1800, "code": ["MOSS-Music"]},
    "megami": {"script": "install/venv_megami.sh", "python": "3.13", "timeout_s": 1500, "code": ["MEGAMI"]},
    "text2fx": {"script": "install/venv_text2fx.sh", "python": "3.10", "timeout_s": 1500, "code": ["text2fx"]},
    "fxnorm": {"script": "install/venv_fxnorm.sh", "python": "3.9", "timeout_s": 1500, "code": ["FxNorm-automix"], "optional": True},
}

code_repos = {
    "beat_this": {"url": "https://github.com/CPJKU/beat_this.git", "commit": "b95c8ab0c58c2d9fcfd40508ae8dffbc05ac4f5c"},
    "SongFormer": {"url": "https://github.com/ASLP-lab/SongFormer.git", "commit": "139b2aa3b14bd1c6d961d0994e9fc975f1ef7fd5", "submodules": True},
    "sam-audio": {"url": "https://github.com/facebookresearch/sam-audio.git", "commit": "bb4c6999d2677c7402360e426afc01ddfad6dce0"},
    "Step-Audio2": {"url": "https://github.com/stepfun-ai/Step-Audio2.git", "commit": "76e272b56c3917a8d7188f18bbb5a65dfc8a0845"},
    "MOSS-Music": {"url": "https://github.com/OpenMOSS/MOSS-Music.git", "commit": "fb6f00169c3b6d469c8c22720df949e047aad1e5"},
    "MEGAMI": {"url": "https://github.com/SonyResearch/MEGAMI.git", "commit": "3b04d8b9f4ea3409532115b13e4c7f0bc2b5e1a1"},
    "text2fx": {"url": "https://github.com/anniejchu/text2fx.git", "commit": "b58e9e092f5587e087e849f8ff9f9be4505fd76f"},
    "LLM2Fx": {"url": "https://github.com/SonyResearch/LLM2Fx.git", "commit": "55883b10b105c0e286a23bb2f990c7e4cfd9aef0"},
    "FxNorm-automix": {"url": "https://github.com/sony/FxNorm-automix.git", "commit": "916bf7e438b43f7f1dda24292dc3fd5d08e0f250"},
}


def hf(id_, repo, dest=None, include=None, exclude=None, gb=None, cache=False, gated=False, rev=None, no_xet=False):
    a = {"id": id_, "kind": "hf_cache" if cache else "hf", "repo_id": repo, "size_gb": gb}
    if not cache: a["dest"] = dest or f"models:hf/{repo}"
    if include: a["include"] = include
    if exclude: a["exclude"] = exclude
    if gated: a["gated"] = True
    if rev: a["revision"] = rev
    if no_xet: a["no_xet"] = True   # alias ids like "gpt2" 404 on the xet token endpoint (seen 2026-12-09); plain HTTP works
    return a


def url(id_, u, dest, gb=None):
    return {"id": id_, "kind": "url", "url": u, "dest": dest, "size_gb": gb}


assets = [
    url("bs-roformer.ckpt", REL + "model_bs_roformer_ep_317_sdr_12.9755.ckpt", "models:audio-separator/model_bs_roformer_ep_317_sdr_12.9755.ckpt", 0.639),
    url("bs-roformer.yaml", REL + "model_bs_roformer_ep_317_sdr_12.9755.yaml", "models:audio-separator/model_bs_roformer_ep_317_sdr_12.9755.yaml"),
    url("karaoke.ckpt", REL + "mel_band_roformer_karaoke_aufr33_viperx_sdr_10.1956.ckpt", "models:audio-separator/mel_band_roformer_karaoke_aufr33_viperx_sdr_10.1956.ckpt", 0.913),
    url("karaoke.yaml", REL + "mel_band_roformer_karaoke_aufr33_viperx_sdr_10.1956_config.yaml", "models:audio-separator/mel_band_roformer_karaoke_aufr33_viperx_sdr_10.1956_config.yaml"),
    url("mel-roformer.ckpt", REL + "vocals_mel_band_roformer.ckpt", "models:audio-separator/vocals_mel_band_roformer.ckpt", 0.913),
    url("mel-roformer.yaml", REL + "vocals_mel_band_roformer.yaml", "models:audio-separator/vocals_mel_band_roformer.yaml"),
    url("htdemucs", "https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/955717e8-8726e21a.th", "models:torch/hub/checkpoints/955717e8-8726e21a.th", 0.084),
    url("beat-this.final0", "https://cloud.cp.jku.at/public.php/dav/files/7ik4RrBKTS273gp/final0.ckpt", "models:beat_this/final0.ckpt", 0.08),
    url("songformer.msd_stats", "https://huggingface.co/minzwon/MusicFM/resolve/main/msd_stats.json", "code:SongFormer/src/SongFormer/ckpts/MusicFM/msd_stats.json"),
    url("songformer.musicfm", "https://huggingface.co/minzwon/MusicFM/resolve/main/pretrained_msd.pt", "code:SongFormer/src/SongFormer/ckpts/MusicFM/pretrained_msd.pt", 1.317),
    url("songformer.ckpt", "https://huggingface.co/ASLP-lab/SongFormer/resolve/main/SongFormer.safetensors", "code:SongFormer/src/SongFormer/ckpts/SongFormer.safetensors", 0.104),
    hf("songformer.muq", "OpenMuQ/MuQ-large-msd-iter", include=["config.json", "model.safetensors"], gb=1.334, cache=True),
    hf("whisper.large-v3", "Systran/faster-whisper-large-v3", gb=3.091),
    url("whisperx.align-en", "https://download.pytorch.org/torchaudio/models/wav2vec2_fairseq_base_ls960_asr_ls960.pth", "models:whisperx-align/wav2vec2_fairseq_base_ls960_asr_ls960.pth", 0.36),
    url("essentia.effnet", ESS + "feature-extractors/discogs-effnet/discogs-effnet-bs64-1.pb", "models:essentia/discogs-effnet-bs64-1.pb", 0.018),
] + [url(f"essentia.{h}.{ext}", ESS + f"classification-heads/{h}/{h}-discogs-effnet-1.{ext}", f"models:essentia/{h}-discogs-effnet-1.{ext}")
     for h in ("genre_discogs400", "mtg_jamendo_moodtheme", "mtg_jamendo_instrument", "danceability", "voice_instrumental") for ext in ("pb", "json")] + [
    hf("sam-audio-large", "facebook/sam-audio-large", gb=14.861, gated=True),
    hf("pe-av-large", "facebook/pe-av-large", gb=8.943),
    hf("music-flamingo", "nvidia/music-flamingo-2601-hf", gb=16.547),
    hf("af-next", "nvidia/audio-flamingo-next-hf", gb=16.546),
    hf("moss-music", "OpenMOSS-Team/MOSS-Music-8B-Instruct", gb=18.119),
    hf("step-mini", "stepfun-ai/Step-Audio-2-mini", gb=17.884),
    hf("step-r11", "stepfun-ai/Step-Audio-R1.1", gb=66.988),
    hf("opt-125m", "facebook/opt-125m", include=["*.json", "*.txt", "pytorch_model.bin"], gb=0.25),
    hf("mistral-7b", "mistralai/Mistral-7B-Instruct-v0.3", exclude=["consolidated.safetensors"], gb=14.5),
    url("megami.fxgen", "https://github.com/SonyResearch/MEGAMI/releases/download/v0/FxGenerator_public.pt", "models:megami/FxGenerator_public.pt", 1.227),
    url("megami.fxproc", "https://github.com/SonyResearch/MEGAMI/releases/download/v0/FxProcessor_public.pt", "models:megami/FxProcessor_public.pt", 0.202),
    url("megami.clapda", "https://github.com/SonyResearch/MEGAMI/releases/download/v0/CLAP_DA_public.pt", "models:megami/CLAP_DA_public.pt", 0.008),
    hf("laion-clap-music", "lukewys/laion_clap", include=["music_audioset_epoch_15_esc_90.14.pt"], gb=2.352),
    hf("fxencoder-pp", "yytung/fxencoder-plusplus", include=["fxenc_plusplus_default.pt"], gb=1.608),
    hf("msclap-2023", "microsoft/msclap", include=["CLAP_weights_2023.pth"], gb=0.69, cache=True),
    hf("gpt2", "gpt2", include=["config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt", "generation_config.json"], gb=0.55, cache=True, no_xet=True),
]

T = "{tools}/"
tools = {
    # ---- splitters
    "bs-roformer": {"venv": "split", "kind": "song", "gpu": True, "assets": ["bs-roformer.ckpt", "bs-roformer.yaml"],
                    "cmd": ["{venv}", T + "run_separator.py", "--model", "model_bs_roformer_ep_317_sdr_12.9755.ckpt", "--map", "Vocals=vocals,Instrumental=instrumental"] + SONG,
                    "expects": [{"type": "stems", "names": ["vocals", "instrumental"], "max_residual_db": -10}], "timeout_s": 900},
    "karaoke": {"venv": "split", "kind": "song", "gpu": True, "needs": ["bs-roformer"], "assets": ["karaoke.ckpt", "karaoke.yaml"],
                "cmd": ["{venv}", T + "run_separator.py", "--model", "mel_band_roformer_karaoke_aufr33_viperx_sdr_10.1956.ckpt",
                        "--map", "Vocals=lead_vocal,Instrumental=backing_vocals", "--input-from", "bs-roformer:vocals"] + SONG,
                "expects": [{"type": "stems", "names": ["lead_vocal", "backing_vocals"], "max_residual_db": -10}], "timeout_s": 900},
    "mel-roformer": {"venv": "split", "kind": "song", "gpu": True, "assets": ["mel-roformer.ckpt", "mel-roformer.yaml"],
                     "cmd": ["{venv}", T + "run_separator.py", "--model", "vocals_mel_band_roformer.ckpt", "--map", "Vocals=vocals,Other=instrumental"] + SONG,
                     "expects": [{"type": "stems", "names": ["vocals", "instrumental"], "max_residual_db": -10}], "timeout_s": 900},
    "htdemucs-4": {"venv": "demucs", "kind": "song", "gpu": True, "assets": ["htdemucs"],
                   "cmd": ["{venv}", T + "run_demucs.py"] + SONG,
                   "expects": [{"type": "stems", "names": ["drums", "bass", "other", "vocals"], "max_residual_db": -10}], "timeout_s": 900},
    "sam-audio": {"venv": "sam", "kind": "song", "gpu": True, "assets": ["sam-audio-large", "pe-av-large"], "optional_env": "SAM_ENABLED",
                  "cmd": ["{venv}", T + "run_sam_audio.py"] + SONG,
                  "expects": [{"type": "stems", "names": ["lead_vocals", "backing_vocals", "bass", "drums"], "max_residual_db": None}], "timeout_s": 2400},
    # ---- measuring
    "beat-this": {"venv": "beat", "kind": "song", "gpu": True, "assets": ["beat-this.final0"], "cmd": ["{venv}", T + "run_beat_this.py"] + SONG,
                  "expects": [{"type": "json", "file": "beats.json", "nonempty": ["beats_seconds", "downbeats_seconds"]}, {"type": "file", "name": "beats.tsv", "min_bytes": 20}], "timeout_s": 600},
    "songformer": {"venv": "songformer", "kind": "song", "gpu": True, "gpu_only": True, "assets": ["songformer.msd_stats", "songformer.musicfm", "songformer.ckpt", "songformer.muq"],
                   "cmd": ["{venv}", T + "run_songformer.py"] + SONG,
                   "expects": [{"type": "json", "file": "sections.json", "nonempty": ["sections"]}], "timeout_s": 900},
    "loudness": {"venv": "lite", "kind": "song", "gpu": False, "uses": ["bs-roformer", "karaoke", "mel-roformer", "htdemucs-4", "sam-audio"],
                 "cmd": ["{venv}", T + "run_loudness.py"] + SONG,
                 "expects": [{"type": "json", "file": "loudness.json", "nonempty": ["song"]}], "timeout_s": 600},
    "librosa": {"venv": "lite", "kind": "song", "gpu": False, "cmd": ["{venv}", T + "run_features.py"] + SONG,
                "expects": [{"type": "json", "file": "features.json", "nonempty": ["key_estimate", "band_energy"]}], "timeout_s": 600},
    "essentia": {"venv": "essentia", "kind": "song", "gpu": False, "assets": [a["id"] for a in assets if a["id"].startswith("essentia.")],
                 "cmd": ["{venv}", T + "run_essentia.py"] + SONG,
                 "expects": [{"type": "json", "file": "essentia.json", "nonempty": ["key_by_profile", "tags"]}], "timeout_s": 900},
    "band-energy": {"venv": "lite", "kind": "song", "gpu": False, "needs_any": ["htdemucs-4", "bs-roformer"], "cmd": ["{venv}", T + "run_band_energy.py"] + SONG,
                    "expects": [{"type": "json", "file": "band_energy.json", "nonempty": ["parts"]}], "timeout_s": 600},
    "whisperx": {"venv": "whisperx", "kind": "song", "gpu": True, "needs_any": ["karaoke", "bs-roformer", "htdemucs-4"], "assets": ["whisper.large-v3", "whisperx.align-en"],
                 "cmd": ["{venv}", T + "run_whisperx.py"] + SONG,
                 "expects": [{"type": "json", "file": "lyrics.json", "nonempty": ["lines"]}, {"type": "file", "name": "lyrics_lines.lrc", "min_bytes": 1}],
                 "smoke_expects": [{"type": "json", "file": "lyrics.json", "keys": ["lines"]}], "timeout_s": 900},
    "song-map": {"venv": "lite", "kind": "song", "gpu": False, "uses": ["beat-this", "songformer", "whisperx", "loudness", "librosa", "essentia", "band-energy"],
                 "cmd": ["{venv}", T + "run_song_map.py"] + SONG,
                 "expects": [{"type": "json", "file": "song_map.json", "keys": ["inputs_found", "markers", "sections", "loudness"]}, {"type": "file", "name": "markers.csv", "min_bytes": 10},
                             {"type": "file", "name": "audacity_labels.txt", "min_bytes": 1}, {"type": "file", "name": "resolve_markers.edl", "min_bytes": 10}], "timeout_s": 300},
    # ---- listeners (one model load, all songs)
    "music-flamingo": {"venv": "nvidia", "kind": "batch", "gpu": True, "needs": ["loudness", "librosa"], "assets": ["music-flamingo"],
                       "cmd": ["{venv}", T + "run_listen.py", "--model-id", "music-flamingo"] + BATCH, "expects": [{"type": "listen"}], "timeout_s": 2700},
    "af-next": {"venv": "nvidia", "kind": "batch", "gpu": True, "needs": ["loudness", "librosa"], "assets": ["af-next"],
                "cmd": ["{venv}", T + "run_listen.py", "--model-id", "af-next"] + BATCH, "expects": [{"type": "listen"}], "timeout_s": 2700},
    "step-mini": {"venv": "step2", "kind": "batch", "gpu": True, "needs": ["loudness", "librosa"], "assets": ["step-mini"],
                  "cmd": ["{venv}", T + "run_listen.py", "--model-id", "step-mini"] + BATCH, "expects": [{"type": "listen"}], "timeout_s": 2700},
    "moss-music": {"venv": "moss", "kind": "batch", "gpu": True, "needs": ["loudness", "librosa"], "assets": ["moss-music"],
                   "cmd": ["{venv}", T + "run_listen.py", "--model-id", "moss-music"] + BATCH, "expects": [{"type": "listen"}], "timeout_s": 2700},
    "step-r11": {"venv": "@system", "kind": "batch", "gpu": True, "needs": ["loudness", "librosa"], "assets": ["step-r11"],
                 "cmd": ["{venv}", T + "run_listen_r11.py"] + BATCH, "expects": [{"type": "listen"}], "timeout_s": 3600},
    # ---- mixers
    "megami": {"venv": "megami", "kind": "song", "gpu": True, "needs": ["htdemucs-4"], "assets": ["megami.fxgen", "megami.fxproc", "megami.clapda", "laion-clap-music", "fxencoder-pp"],
               "cmd": ["{venv}", T + "run_megami.py"] + SONG,
               "expects": [{"type": "wav", "glob": "mix_megami.wav", "min": 1}, {"type": "json", "file": "soundtrap_settings.json", "keys": ["tracks"]}], "timeout_s": 1500},
    "text2fx": {"venv": "text2fx", "kind": "song", "gpu": True, "needs": ["music-flamingo"], "assets": ["msclap-2023", "gpt2"],
                "cmd": ["{venv}", T + "run_text2fx.py"] + SONG,
                "expects": [{"type": "wav", "glob": "mix_text2fx_*.wav", "min": 1}, {"type": "json", "file": "soundtrap_settings.json", "nonempty": ["tracks"]}], "timeout_s": 1500},
    "llm2fx": {"venv": "nvidia", "kind": "song", "gpu": True, "needs": ["htdemucs-4", "music-flamingo"], "assets": ["mistral-7b"], "code": ["LLM2Fx"],
               "cmd": ["{venv}", T + "run_llm2fx.py"] + SONG,
               "expects": [{"type": "wav", "glob": "mix_llm2fx.wav", "min": 1}, {"type": "json", "file": "soundtrap_settings.json", "nonempty": ["tracks"]}], "timeout_s": 1200},
    "fxnorm": {"venv": "fxnorm", "kind": "song", "gpu": True, "gpu_only": True, "needs": ["htdemucs-4"], "optional": True,
               "cmd": ["{venv}", T + "run_fxnorm.py"] + SONG,
               "expects": [{"type": "wav", "glob": "mix_fxnorm.wav", "min": 1}, {"type": "json", "file": "soundtrap_settings.json", "keys": ["tracks"]}], "timeout_s": 1200},
    "mix-finish": {"venv": "lite", "kind": "song", "gpu": False, "uses": ["megami", "text2fx", "llm2fx", "fxnorm"],
                   "cmd": ["{venv}", T + "run_mix_finish.py"] + SONG,
                   "expects": [{"type": "json", "file": "compare.json", "nonempty": ["mixes"]}, {"type": "wav", "glob": "matched/*.wav", "min": 2, "same_length": False},
                               {"type": "json", "file": "soundtrap_all.json"}], "timeout_s": 600},
}

dropped = {
    "all-in-one": "dropped by decision (install fragility; Beat This! + SongFormer cover beats/sections)",
    "dasp-as-mixer": "dropped by decision (dasp stays only as the EQ/compressor engine inside Text2FX and LLM2Fx)",
    "stemfx": "dropped by decision",
    "voxtral and other listeners from v1": "not in the parent's decision list",
}

manifest = {"version": 2, "created": "2026-12-09", "timezone": "America/Detroit",
            "roots": {"bk": "/workspace/bk", "kit": "/workspace/bk/kit", "models": "/workspace/bk/models", "code": "/workspace/bk/code",
                      "venvs": "/workspace/bk/venvs", "out": "/workspace/bk/out", "inputs": "/workspace/bk/inputs", "state": "/workspace/bk/state"},
            "dest_prefixes": {"models:": "/workspace/bk/models/", "code:": "/workspace/bk/code/"},
            "status_rules": "a tool is ok for a song only if its process exited 0 AND every 'expects' check passes (tools/validate.py); exit 10 = skipped",
            "venvs": venvs, "code_repos": code_repos, "assets": assets, "tools": tools, "dropped": dropped}


def yaml_dump(o, ind=0):
    sp = "  " * ind; out = []
    if isinstance(o, dict):
        for k, v in o.items():
            if isinstance(v, (dict, list)) and v:
                out.append(f"{sp}{json.dumps(str(k))}:"); out.append(yaml_dump(v, ind + 1))
            else:
                out.append(f"{sp}{json.dumps(str(k))}: {json.dumps(v)}")
    else:
        for v in o:
            if isinstance(v, (dict, list)) and v:
                body = yaml_dump(v, ind + 1).splitlines()
                out.append(f"{sp}- {body[0].strip()}"); out += body[1:]
            else:
                out.append(f"{sp}- {json.dumps(v)}")
    return "\n".join(out)


if __name__ == "__main__":
    (ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (ROOT / "manifest.yaml").write_text("# generated by scripts/build_manifest.py from the same data as manifest.json; do not hand-edit\n" + yaml_dump(manifest) + "\n")
    print(f"tools {len(tools)}, venvs {len(venvs)}, repos {len(code_repos)}, assets {len(assets)}")
