"""Controlli oggettivi sull'export: formato, durate A/V, volume, e sync ritrascrivendo il risultato.

  python Programma/verify.py NOME
  python Programma/verify.py NOME --cuts      solo i tagli che cadono sulla voce: pochi secondi, prima del render
"""
import argparse
import difflib
import re
import statistics

import numpy as np

from analyze import extract_wav, read_wav, transcribe
from common import cli, ffmpeg, final_video, load_json, load_plan, probe, project_dir, work_dir
from subs import norm


def word_goes_on(db, i, limit, pause=5):
    """La fine cade in una micro-pausa dentro una parola ("sic-uro") o attaccata alla successiva: il suono riprende
    entro 0,1 s. Restituisce il primo punto con una pausa vera, o None se la fine va bene."""
    if not (db[i:i + pause] > limit + 3).any():
        return None
    j = i
    while j < len(db) and (db[j:j + pause] > limit).any():
        j += 1
    return j


def voice_cuts(p, pdir, below_db=20, side_s=0.04):
    """Tagli in cui l'audio è forte sia prima sia dopo il confine: probabile parola troncata.
    La soglia è relativa al parlato della sorgente; dice anche dove cade il primo punto quieto."""
    hop, levels, found = 0.02, {}, []
    tl = p["timeline"]
    for k, s in enumerate(tl):
        wav = pdir / "analysis" / f"{s['source']}.wav"
        if s.get("captions") is False or not wav.is_file():
            continue
        if s["source"] not in levels:
            x, n = read_wav(wav), int(16000 * hop)
            x = x[:len(x) // n * n].reshape(-1, n)
            db = 20 * np.log10(np.sqrt((x ** 2).mean(1)) + 1e-6)
            levels[s["source"]] = db, np.percentile(db, 90) - below_db
        db, limit = levels[s["source"]]
        near = max(1, round(side_s / hop))
        end = s["start"] + s["src_len"]
        prev, nxt = tl[k - 1] if k else None, tl[k + 1] if k + 1 < len(tl) else None
        edges = []
        if not (prev and prev["source"] == s["source"] and abs(prev["start"] + prev["src_len"] - s["start"]) < 0.05):
            edges.append(("inizio", s["start"], s["t0"], -1))
        if not (nxt and nxt["source"] == s["source"] and abs(nxt["start"] - end) < 0.05):
            edges.append(("fine", end, s["t0"] + s["duration"], 1))
        for name, t, at, step in edges:
            i = round(t / hop)
            around = db[max(0, i - near):i + near]
            if not len(around):
                continue
            j = i
            if around.min() <= limit:
                j = word_goes_on(db, i, limit) if name == "fine" else None
                if j is None:
                    continue
            while 0 <= j < len(db) and db[j] > limit:
                j += step
            found.append(f"{s['id']} {name} {t:.2f}s (nel video {at:.2f}s): punto quieto a {j * hop:.2f}s")
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--model", default="large-v3-turbo")
    ap.add_argument("--cuts", action="store_true")
    a = ap.parse_args()
    p, pdir = load_plan(a.project), project_dir(a.project)
    cuts = voice_cuts(p, pdir)
    print("Tagli sulla voce, da riascoltare:\n  " + "\n  ".join(cuts) if cuts else "OK    nessun taglio cade sulla voce")
    if a.cuts:
        return 0
    out, fps, failed = p["preset"]["output"], p["preset"]["output"]["fps"], []

    def check(ok, label):
        print(("OK    " if ok else "ERRORE ") + label)
        if not ok:
            failed.append(label)

    folder = work_dir(a.project)
    master, clean = final_video(a.project), folder / "capcut_kit" / "clean.mp4"
    if p["plan"].get("effects"):  # il video da consegnare è quello con gli effetti
        check(master.is_file() and master.stat().st_mtime >= clean.stat().st_mtime, f"{master.name} aggiornato all'ultimo render")
        if failed:
            print("Lancia Programma/effects.py e poi di nuovo verify.py")
            return 1
    for f in (master, clean):
        i = probe(f)
        check((i["width"], i["height"]) == (out["width"], out["height"]) and abs(i["fps_avg"] - fps) < 0.01,
              f"{f.name}: {i['width']}x{i['height']} a {i['fps_avg']} fps")
        check(abs(i["video_duration"] - p["duration"]) < 1.5 / fps and abs(i["audio_duration"] - p["duration"]) < 0.05,
              f"{f.name}: piano {p['duration']:.3f}s, video {i['video_duration']:.3f}s, audio {i['audio_duration']:.3f}s")

    log = ffmpeg(["-i", master, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"], loglevel="info").stderr
    lufs, peak = (float(re.findall(k, log)[-1]) for k in (r"I:\s+(-?[\d.]+) LUFS", r"Peak:\s+(-?[\d.]+) dBFS"))
    check(peak <= -0.5, f"volume: {lufs:.1f} LUFS, picco {peak:.1f} dBTP")

    expected = load_json(folder / "build" / "timeline.json")["words"]
    if expected:
        wav = folder / "build" / "verify.wav"
        extract_wav(master, wav)
        lang = next(iter(load_json(pdir / "analysis" / "transcript.json")["sources"].values()))["language"]
        got = transcribe([("m", wav)], a.model, lang)["m"]["words"]
        A, B = [norm(w["raw"]) for w in expected], [norm(w["word"]) for w in got]
        blocks = [o for o in difflib.SequenceMatcher(None, A, B, autojunk=False).get_opcodes()]
        off, missing = [], []
        for tag, i1, i2, j1, _ in blocks:
            if tag == "equal":
                off += [got[j1 + k]["start"] - expected[i1 + k]["start"] for k in range(i2 - i1)]
            else:
                missing += [f"{expected[i]['raw']} @{expected[i]['start']:.2f}s" for i in range(i1, i2)]
        check(len(off) >= 0.85 * len(A), f"parole ritrovate nell'export: {len(off)}/{len(A)}")
        if off:
            med, worst = statistics.median(off), sorted(map(abs, off))[int(0.95 * (len(off) - 1))]
            check(abs(med) < 0.08 and worst < 0.35, f"sottotitoli rispetto alla voce: mediana {med * 1000:+.0f} ms, 95% entro {worst * 1000:.0f} ms")
        if missing:
            print("Da riascoltare (parola tagliata o trascritta diversamente): " + "; ".join(missing[:20]))
    print("Ritmo, crop e battute non sono verificabili così: guarda le griglie di look.py e poi il video.")
    return 1 if failed else 0


if __name__ == "__main__":
    cli(main)
