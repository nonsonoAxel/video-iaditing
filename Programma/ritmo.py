"""Tempo di un brano (o dell'audio di un video): BPM, attacco del primo battito, volume di ogni battito.

  python Programma/ritmo.py "brano.mp3" [--da 80 --a 180]

Serve a scegliere drop, pause e stacchi. Vale solo per brani a tempo costante. Con voce o rumore sopra è una stima.
"""
import argparse
import subprocess

import numpy as np

from common import StudioError, cli, tool


def read(path, sr, ch):
    r = subprocess.run([tool("ffmpeg"), "-v", "error", "-i", str(path), "-vn", "-ac", str(ch), "-ar", str(sr), "-f", "f32le", "-"], capture_output=True)
    if r.returncode or not r.stdout:
        raise StudioError(f"audio non leggibile: {path}")
    return np.frombuffer(r.stdout, np.float32).reshape(-1, ch)


def tempo(path, lo=80, hi=180):
    """(bpm, secondi del primo battito, campioni mono a 48 kHz)"""
    sr, h, n = 22050, 128, 1024
    x = read(path, sr, 1)[:, 0]
    w, f = np.hanning(n), np.fft.rfftfreq(n, 1 / sr)
    L = np.log1p(20 * np.abs(np.fft.rfft(np.lib.stride_tricks.sliding_window_view(x, n)[::h] * w, axis=1)))
    up = np.maximum(0, np.diff(L, axis=0))
    on, low, t = up.sum(1), up[:, f < 150].sum(1), (np.arange(len(up)) + 1) * h / sr + n / 2 / sr
    power = lambda b, m: abs(np.sum(on * np.exp(-2j * np.pi * t * b * m / 60)))
    score = lambda b: power(b, 1) + power(b, 2) + power(b, 4)
    bpm = max(np.arange(lo, hi, .05), key=score)
    bpm = max(np.arange(bpm - .06, bpm + .06, .005), key=score)
    if abs(bpm - round(bpm)) < .03:
        bpm = float(round(bpm))
    p = 60 / bpm
    phase = max(np.arange(0, p, .002), key=lambda o: np.interp(np.arange(o, t[-1], p), t, low).mean())
    # attacco vero: la salita più ripida attorno ai battiti, mediana su tutto il brano
    y = read(path, 48000, 1)[:, 0]
    e, late = np.sqrt(np.convolve(y * y, np.ones(96) / 96, "same")), []
    for k in range(1, int((len(y) / 48000 - phase) / p) - 1):
        a = int((phase + k * p - .06) * 48000)
        if a > 0:
            s = e[a:a + 5760]
            up = s[240:] - s[:-240]
            if up.max() > .3 * e.max():
                late.append((up.argmax() + 120) / 48000 - .06)
    first = phase + (float(np.median(late)) if late else 0)
    return bpm, first, y


def analyse(path, lo, hi):
    bpm, first, y = tempo(path, lo, hi)
    p = 60 / bpm
    print(f"bpm {bpm:.3f}   primo_battito {first:.4f}   durata {len(y) / 48000:.1f}s\nVolume dei battiti in dB, 4 per riga. Se il tempo pare doppio o dimezzato, restringi con --da --a")
    for k in range(0, int((len(y) / 48000 - first) / p) - 3, 4):
        v = [20 * np.log10(np.sqrt((y[int((first + (k + i) * p) * 48000):int((first + (k + i + 1) * p) * 48000)] ** 2).mean()) + 1e-6) for i in range(4)]
        print(f"{k:4d} {first + k * p:7.2f}s " + " ".join(f"{q:6.1f}" for q in v))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("brano")
    ap.add_argument("--da", type=float, default=80, help="BPM minimo, non secondi")
    ap.add_argument("--a", type=float, default=180, help="BPM massimo, non secondi")
    a = ap.parse_args()
    if not 0 < a.da < a.a:
        raise StudioError("--da e --a sono i BPM minimo e massimo, per esempio --da 80 --a 180")
    analyse(a.brano, a.da, a.a)


if __name__ == "__main__":
    cli(main)
