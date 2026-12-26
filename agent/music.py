"""Background music: a random track from assets/music, or a soft generated pad if none."""
import random
import numpy as np
import soundfile as sf
from . import config


def pick_or_make(duration, out):
    tracks = [p for p in (config.ASSETS / "music").glob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg")]
    if tracks:
        return random.choice(tracks)
    sr = 44100
    n = int(duration * sr)
    t = np.arange(n) / sr
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    progs = [[[50, 62, 66, 69], [47, 59, 62, 66], [43, 59, 62, 67], [45, 61, 64, 69]],
             [[48, 60, 64, 67], [45, 57, 60, 64], [41, 57, 60, 65], [43, 59, 62, 67]]]
    chords = random.choice(progs)
    L = 4.5
    rng = np.random.default_rng()
    y = np.zeros(n)
    for i in range(int(np.ceil(duration / L))):
        c, s = chords[i % 4], i * L
        for m in c:
            seg = (t >= s - 0.2) & (t < s + L + 2.5)
            tt = t[seg] - s
            env = np.clip((tt + 0.2) / 1.6, 0, 1) * np.clip((L + 2.5 - tt) / 2.5, 0, 1)
            w = sum(np.sin(2 * np.pi * hz(m) * (1 + d) * tt + rng.uniform(0, 6)) for d in (-0.003, 0, 0.004))
            y[seg] += 0.05 * env * w * (1.6 if m < 52 else 1)
        arp = [c[1] + 12, c[2] + 12, c[3] + 12, c[2] + 12]
        for j in range(6):
            st = s + 0.4 + j * 0.75
            seg = (t >= st) & (t < st + 3)
            tt = t[seg] - st
            f = hz(arp[j % 4])
            y[seg] += 0.035 * np.exp(-tt * 1.6) * (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt)) * np.clip(tt / 0.01, 0, 1)
    ir_len = int(2.5 * sr)
    ir = rng.standard_normal(ir_len) * np.exp(-np.arange(ir_len) / sr * 2.2)
    ir /= np.abs(ir).sum() / 6
    N = 1 << int(np.ceil(np.log2(n + ir_len)))
    wet = np.fft.irfft(np.fft.rfft(y, N) * np.fft.rfft(ir, N), N)[:n]
    mix = (0.6 * y + 0.5 * wet) * np.clip(t / 2, 0, 1) * np.clip((duration - t) / 2.5, 0, 1)
    mix /= np.abs(mix).max() * 1.1
    sf.write(out, np.stack([mix, np.roll(mix, int(0.012 * sr))], 1), sr)
    return out
