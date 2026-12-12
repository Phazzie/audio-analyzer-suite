#!/usr/bin/env python3
"""Essentia (essentia-tensorflow venv): key with four key profiles plus the one picked for the song's genre, tempo,
and tag models on the Discogs-EffNet embedding: genre (Discogs 400 styles), mood/theme (MTG-Jamendo), instruments
(MTG-Jamendo), danceability, voice vs instrumental. Model files: $MODEL_ROOT/essentia/*.pb + *.json.
Key profiles: edma = electronic dance music, bgate = pop/rock-style, temperley and krumhansl = general/classical."""
import json, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import base_parser, info, say, write_json

HEADS = {"genre": "genre_discogs400-discogs-effnet-1", "mood_theme": "mtg_jamendo_moodtheme-discogs-effnet-1",
         "instruments": "mtg_jamendo_instrument-discogs-effnet-1", "danceability": "danceability-discogs-effnet-1",
         "voice_instrumental": "voice_instrumental-discogs-effnet-1"}
PROFILE_FOR_PARENT = {"Electronic": "edma", "Hip Hop": "edma", "Reggae": "edma",
                      "Rock": "bgate", "Pop": "bgate", "Funk / Soul": "bgate", "Blues": "bgate", "Latin": "bgate",
                      "Folk, World, & Country": "bgate", "Jazz": "temperley", "Classical": "temperley",
                      "Stage & Screen": "temperley"}


def head_io(meta):
    sch = meta.get("schema", {})
    inp = sch.get("inputs", [{}])[0].get("name", "model/Placeholder")
    outs = sch.get("outputs", [])
    out = next((o["name"] for o in outs if o.get("output_purpose") == "predictions"), outs[0]["name"] if outs else "model/Softmax")
    return inp, out


def main():
    ap = base_parser("essentia key + tags"); ap.add_argument("--top", type=int, default=5)
    a = ap.parse_args()
    import essentia.standard as es
    mdir = Path(a.model_root) / "essentia"
    audio44 = es.MonoLoader(filename=a.song, sampleRate=44100, resampleQuality=4)()
    keys = {}
    for prof in ("edma", "bgate", "temperley", "krumhansl"):
        k, s, strength = es.KeyExtractor(profileType=prof, sampleRate=44100)(audio44)[:3]
        keys[prof] = {"key": f"{k} {s}", "strength": round(float(strength), 3)}
    bpm, beats, conf = es.RhythmExtractor2013(method="multifeature")(audio44)[:3]
    res = {"file_seconds": round(info(a.song)["seconds"], 3), "tempo_bpm": round(float(bpm), 2),
           "tempo_confidence": round(float(conf), 2), "key_by_profile": keys, "tags": {}}
    audio16 = es.MonoLoader(filename=a.song, sampleRate=16000, resampleQuality=4)()
    emb = es.TensorflowPredictEffnetDiscogs(graphFilename=str(mdir / "discogs-effnet-bs64-1.pb"), output="PartitionedCall:1")(audio16)
    for name, stem in HEADS.items():
        meta = json.loads((mdir / f"{stem}.json").read_text())
        inp, out = head_io(meta)
        pred = es.TensorflowPredict2D(graphFilename=str(mdir / f"{stem}.pb"), input=inp, output=out)(emb)
        mean = np.asarray(pred).mean(axis=0)
        labels = meta["classes"]
        order = np.argsort(-mean)
        top = [{"label": labels[i], "score": round(float(mean[i]), 4)} for i in order[:a.top if len(labels) > 2 else len(labels)]]
        res["tags"][name] = top
    top_genre = res["tags"]["genre"][0]["label"]
    parent = top_genre.split("---")[0]
    prof = PROFILE_FOR_PARENT.get(parent, "temperley")
    res["key_for_genre"] = {"top_genre": top_genre, "profile_used": prof, **keys[prof],
                            "profiles_agree": len({v["key"] for v in keys.values()}) == 1}
    write_json(Path(a.out) / "essentia.json", res)
    say(f"key {res['key_for_genre']['key']} ({prof}, genre {top_genre}), tempo {res['tempo_bpm']}")


if __name__ == "__main__":
    main()
