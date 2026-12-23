"""Misura un video di riferimento, per ricavarne uno stile di montaggio.

  python Programma/reference.py VIDEO [--parole]

Tagli e durata delle inquadrature, neri, volume, tempo della musica e quanti tagli cadono sul battito. --parole aggiunge la trascrizione.
Le immagini si guardano con look.py: qui ci sono solo i numeri.
"""
import argparse
import re
import statistics
import tempfile
from pathlib import Path

from analyze import extract_wav, transcribe
from common import StudioError, cli, ffmpeg, probe
from ritmo import tempo


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--parole", action="store_true")
    ap.add_argument("--lungo", action="store_true", help="analizza anche un video di oltre un'ora")
    a = ap.parse_args()
    video = Path(a.video).resolve()
    if not video.is_file():
        raise StudioError(f"video mancante: {a.video}")
    i = probe(video)
    dur = i["duration"]
    if dur > 3600 and not a.lungo:
        raise StudioError(f"dura {dur / 60:.0f} minuti: sembra una diretta, non un video montato. Chiedi un video più preciso, oppure --lungo")
    print(f"{i['width']}x{i['height']}, {i['fps_avg']:g} fps, {dur:.1f}s")

    log = ffmpeg(["-i", video, "-an", "-vf", "fps=30,scale=320:-2,blackdetect=d=0.1:pix_th=0.06,scdet=threshold=12", "-f", "null", "-"], loglevel="info").stderr
    cuts = []
    for t in map(float, re.findall(r"lavfi\.scd\.time: ([\d.]+)", log)):
        if not cuts or t - cuts[-1] > .15:  # un lampo conta una volta sola
            cuts.append(t)
    edges = [0.0, *cuts, dur]
    shots = [b - a for a, b in zip(edges, edges[1:])]
    print(f"\nTagli netti: {len(cuts)} (le dissolvenze lente possono sfuggire; lampi ed esplosioni possono sembrare tagli: controlla con look.py)")
    print(f"Inquadrature: mediana {statistics.median(shots):.2f}s, minima {min(shots):.2f}s, massima {max(shots):.2f}s")
    print("Secondi dei tagli: " + " ".join(f"{t:.2f}" for t in cuts[:200]))
    print("Tagli ogni 10 s: " + " ".join(str(sum(k <= t < k + 10 for t in cuts)) for k in range(0, int(dur) + 1, 10)))
    print("Neri: " + (", ".join(f"{float(s):.2f}-{float(e):.2f}" for s, e in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", log)) or "nessuno"))
    if not i["has_audio"]:
        print("\nNessun audio")
        return
    log = ffmpeg(["-i", video, "-vn", "-af", "ebur128", "-f", "null", "-"], loglevel="info").stderr
    print(f"\nVolume: {re.findall(r'I:\s+(-?[\d.]+) LUFS', log)[-1]} LUFS, escursione {re.findall(r'LRA:\s+([\d.]+) LU', log)[-1]} LU")
    if dur > 8:
        bpm, first, _ = tempo(video)
        beat = 60 / bpm
        off = [abs((t - first + beat / 2) % beat - beat / 2) for t in cuts]
        near = f"{sum(o < .07 for o in off)}/{len(off)} tagli entro 0,07 s da un battito (a caso sarebbero circa {.14 / beat * len(off):.0f})"
        print(f"Tempo stimato: {bpm:.1f} BPM; {near}. Conta solo se c'è musica ritmata")
    if a.parole:
        with tempfile.TemporaryDirectory() as d:
            wav = Path(d) / "a.wav"
            extract_wav(video, wav)
            for s in transcribe([("v", wav)])["v"]["sentences"]:
                print(f"  {s['start']:7.2f}-{s['end']:.2f}  {s['text']}")


if __name__ == "__main__":
    cli(main)
