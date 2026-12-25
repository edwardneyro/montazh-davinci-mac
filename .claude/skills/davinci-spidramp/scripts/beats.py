"""Реальные удары трека: бочка (30-150 Гц), хлопок или малый (1.5-5 кГц), темп и громкость по секундам.
python beats.py <трек>
Только читает файл и печатает результат. Резать по ударам отсюда, а не по ровной сетке BPM."""
import argparse
import sys

import librosa
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser()
ap.add_argument("music")
ap.add_argument("--strong", type=float, default=0.8, help="порог сильного удара, 0-1")
a = ap.parse_args()

HOP, SR = 128, 22050
y, _ = librosa.load(a.music, sr=SR)
S = np.abs(librosa.stft(y, n_fft=2048, hop_length=HOP))
freq = librosa.fft_frequencies(sr=SR, n_fft=2048)
t = librosa.frames_to_time(np.arange(S.shape[1]), sr=SR, hop_length=HOP)


def hits(lo, hi):
    e = np.log1p(S[(freq >= lo) & (freq < hi)].sum(0))
    x = np.maximum(0, np.diff(e, prepend=e[0]))
    x = x / (np.percentile(x, 99.5) + 1e-9)
    p = librosa.util.peak_pick(x, pre_max=8, post_max=8, pre_avg=20, post_avg=20, delta=0.25, wait=20)
    return [(round(float(t[i]), 2), min(1.0, float(x[i]))) for i in p]


kick, snare = hits(30, 150), hits(1500, 5000)
tempo = float(np.atleast_1d(librosa.feature.tempo(y=y, sr=SR))[0])
rms = [round(float(20 * np.log10(np.sqrt(np.mean(y[i:i + SR] ** 2)) + 1e-6))) for i in range(0, len(y), SR)]
print(f"Темп около {tempo:.0f} BPM, бочек {len(kick)}, хлопков {len(snare)}")
print("Сильные бочки, с:", [h for h, f in kick if f >= a.strong])
print("Остальные бочки, с:", [h for h, f in kick if f < a.strong])
print("Сильные хлопки, с:", [h for h, f in snare if f >= a.strong])
print("Громкость по секундам, дБ:", rms)
