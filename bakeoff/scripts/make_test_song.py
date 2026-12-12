#!/usr/bin/env python3
"""Synthetic test song for box-side tests (no real music needed): 120 BPM, kick/snare/hat, bass line, chords,
and a sung-vowel 'voice' (harmonics + vibrato + formants) in the verse/chorus. Sections: intro 8 bars without voice,
verse, chorus (louder, more hats). Stereo, 24-bit WAV at the chosen rate. It has no words, so lyric timing will
honestly find none."""
import argparse
import numpy as np
import soundfile as sf


def env_exp(n, sr, tau):
    return np.exp(-np.arange(n) / (tau * sr))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--seconds", type=float, default=48.0)
    ap.add_argument("--sr", type=int, default=48000); ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args(); sr = a.sr; n = int(a.seconds * sr); rng = np.random.default_rng(a.seed)
    bpm = 120; beat = 60 / bpm; L = np.zeros((n, 2)); t = np.arange(n) / sr
    bars = int(a.seconds / (4 * beat))
    roots = [55.0, 73.42, 61.74, 49.0]                     # A1 D2 B1 G1
    for bar in range(bars):
        sec = "intro" if bar < 8 else ("verse" if (bar // 8) % 2 == 1 else "chorus")
        gain = 0.6 if sec == "intro" else (0.8 if sec == "verse" else 1.0)
        for b in range(4):
            s = int((bar * 4 + b) * beat * sr)
            if s >= n: break
            if b in (0, 2):   # kick
                m = min(int(0.25 * sr), n - s); tt = np.arange(m) / sr
                k = np.sin(2 * np.pi * (50 + 80 * np.exp(-tt * 30)) * tt) * env_exp(m, sr, 0.08)
                L[s:s + m] += 0.7 * gain * k[:, None]
            if b in (1, 3):   # snare
                m = min(int(0.2 * sr), n - s)
                sn = rng.standard_normal(m) * env_exp(m, sr, 0.05) * 0.35 + np.sin(2 * np.pi * 190 * np.arange(m) / sr) * env_exp(m, sr, 0.03) * 0.2
                L[s:s + m, 0] += gain * sn; L[s:s + m, 1] += gain * sn * 0.9
            for h in range(2 if sec != "chorus" else 4):   # hats
                hs = s + int(h * beat / (2 if sec != "chorus" else 4) * sr); m = min(int(0.04 * sr), n - hs)
                if m <= 0: continue
                hh = np.diff(rng.standard_normal(m + 1)) * env_exp(m, sr, 0.01) * 0.08
                L[hs:hs + m, 0] += gain * hh * 0.6; L[hs:hs + m, 1] += gain * hh
        s = int(bar * 4 * beat * sr); e = min(int((bar + 1) * 4 * beat * sr), n); tt = np.arange(e - s) / sr
        f0 = roots[bar % 4]
        bass = np.sign(np.sin(2 * np.pi * f0 * tt)) * 0.12 + np.sin(2 * np.pi * f0 * tt) * 0.2
        L[s:e] += gain * bass[:, None] * 0.8
        chord = sum(np.sin(2 * np.pi * f0 * 4 * r * tt) for r in (1, 1.26, 1.5)) * 0.04
        L[s:e, 0] += gain * chord; L[s:e, 1] += gain * chord * 0.7
        if sec != "intro":   # voice: sung vowel, notes per half bar
            for half in range(2):
                hs = s + int(half * 2 * beat * sr); he = min(hs + int(1.8 * beat * sr), e)
                if hs >= e: break
                tv = np.arange(he - hs) / sr; fv = f0 * 4 * (1.5 if half else 1.26) * (1 + 0.01 * np.sin(2 * np.pi * 5.5 * tv))
                ph = 2 * np.pi * np.cumsum(fv) / sr
                v = sum((1 / k) * np.sin(k * ph) * (1.0 if 600 < k * fv.mean() < 1200 or 2200 < k * fv.mean() < 3000 else 0.3) for k in range(1, 18))
                v *= np.minimum(1, tv / 0.05) * np.minimum(1, (tv[-1] - tv) / 0.1) * 0.09
                L[hs:he] += v[:, None] * np.array([0.95, 1.0])
    L /= max(1.0, np.abs(L).max() / 0.89)
    sf.write(a.out, L.astype(np.float32), sr, subtype="PCM_24")
    print(a.out, f"{a.seconds}s {sr}Hz peak {np.abs(L).max():.3f}")


if __name__ == "__main__":
    main()
