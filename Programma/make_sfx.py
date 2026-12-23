"""Sintetizza i suoni degli effetti in libreria/sfx (48 kHz mono, nessuna licenza da citare).

  python Programma/make_sfx.py
"""
import wave

import numpy as np

from common import LIBRARY, cli

R, rng = 48000, np.random.default_rng(7)


def tt(d):
    return np.arange(int(d * R)) / R


def band(x, lo, hi):
    F, f = np.fft.rfft(x), np.maximum(np.fft.rfftfreq(len(x), 1 / R), 1)
    return np.fft.irfft(F * np.exp(-(np.maximum(0, np.log2(f / hi)) * 2) ** 2 - (np.maximum(0, np.log2(lo / f)) * 2) ** 2), len(x))


def sweep(d, f0, f1, peak):
    n, k = int(d * R), 14
    x, out = rng.standard_normal(n), np.zeros(n)
    for i in range(k):
        c = f0 * (f1 / f0) ** (i / (k - 1))
        out += band(x, c * .7, c * 1.3) * np.exp(-((np.linspace(0, k - 1, n) - i) / .9) ** 2)
    return out * np.sin(np.pi * np.interp(np.linspace(0, 1, n), [0, peak, 1], [0, .5, 1])) ** 2


def bell(partials, d, decay, attack=.006):
    t = tt(d)
    x = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * decay * (1 + .5 * i)) for i, (f, a) in enumerate(partials))
    return x * np.minimum(1, t / attack)


def place(d, parts):
    x = np.zeros(int(d * R))
    for at, y in parts:
        i = int(at * R)
        y = y[:len(x) - i]
        x[i:i + len(y)] += y
    return x


def room(x, wet=.16, d=.35):
    """Un filo di riverbero: toglie il carattere secco del suono sintetico."""
    ir = rng.standard_normal(int(d * R)) * np.exp(-tt(d) * 16)
    ir = band(ir, 300, 3500)
    n = len(x) + len(ir)
    y = np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(ir / np.sqrt((ir ** 2).sum()), n), n)
    return np.pad(x, (0, len(ir))) + wet * y


def pop(f):
    t = tt(.14)
    return np.sin(2 * np.pi * np.cumsum(f + f * 1.7 * np.exp(-t * 45)) / R) * np.exp(-t * 34) * np.minimum(1, t / .003)


def key():
    t = tt(.03)
    return band(rng.standard_normal(len(t)), 900, 1900) * np.exp(-t * 190) * rng.uniform(.6, 1)


def sounds():
    t = tt(.8)
    thud = np.sin(2 * np.pi * np.cumsum(46 + 75 * np.exp(-t * 20)) / R) * np.exp(-t * 6) * np.minimum(1, t / .004)
    womp = []
    for i, f in enumerate((233.1, 220, 207.7)):  # tre note che scendono, smorzate: "peccato" senza cicalino
        q = tt(.2 if i < 2 else .5)
        vib = 1 + (.012 * np.sin(2 * np.pi * 6 * q) if i == 2 else 0)
        ph = 2 * np.pi * np.cumsum(f * vib * np.ones_like(q)) / R
        env = np.minimum(1, q / .02) * np.minimum(1, (q[-1] - q) / .07)
        womp.append((i * .19, (np.sin(ph) + .45 * np.sin(2 * ph) + .2 * np.sin(3 * ph)) * env))
    return {
        "pop": pop(260),
        "pop_alto": pop(330),
        "ding": room(place(1.2, [(0, bell([(1046.5, 1), (2093, .22)], 1, 6)), (.11, bell([(1568, .9), (3136, .16)], 1, 5))])),
        "tonfo": thud,
        "peccato": room(place(1.0, womp), .12),
        "no": room(place(.45, [(0, bell([(196, 1), (392, .4), (588, .15)], .2, 14)), (.13, bell([(155.6, 1), (311, .4), (467, .15)], .3, 11))]), .1),
        "avviso": room(place(.7, [(0, bell([(880, 1), (1760, .15)], .3, 11)), (.15, bell([(880, .8), (1760, .12)], .4, 9))])),
        "fruscio": sweep(.45, 260, 1300, .6),
        "tasto": key(),
        "brillio": room(place(1.4, [(i * .08, bell([(f, 1 - i * .12), (2 * f, .12)], .8, 8)) for i, f in enumerate((1046.5, 1318.5, 1568, 2093))])),
        "vento": band(rng.standard_normal(int(1.8 * R)), 250, 800) * np.interp(tt(1.8), [0, .4, 1.1, 1.8], [0, 1, .6, 0]) * (1 + .3 * np.sin(tt(1.8) * 7)),
    }


def main():
    for name, x in sounds().items():
        x = x / np.abs(x).max() * .9
        n = int(.008 * R)
        x[-n:] *= np.linspace(1, 0, n)
        with wave.open(str(LIBRARY / "sfx" / f"{name}.wav"), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(R)
            f.writeframes((x * 32767).astype("<i2").tobytes())
        print(f"{name}.wav {len(x) / R:.2f}s")


if __name__ == "__main__":
    cli(main)
