"""Scheda della registrazione, da leggere prima di scegliere i momenti: frasi con i punti di taglio già puliti e, per i giochi a round, un'immagine per round.

  python Programma/scheda.py NOME --preset "STILE" --profile INQUADRATURA    dopo analyze.py

Stampa tutto e lo salva in Progetti/NOME/analysis/scheda.txt. I round si cercano solo se lo stile ha `max_empty_s` in `effects`.
"""
import argparse
import subprocess
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from analyze import read_wav
from common import FONTS, ROOT, cli, load_json, load_preset, load_profile, project_dir, region_rect, rel, tool

HOP = .02


# ---------------------------------------------------------------- Schermate del gioco (usate anche da verify.py)

def game_region(preset, layout):
    """Nome della parte di gioco di un layout, o None se c'è solo la webcam."""
    return next((r["region"] for r in preset["layouts"][layout]["regions"] if r["region"] != "facecam"), None)


def grab(path, rect, a, length, fps=10):
    """Fotogrammi della zona indicata, rimpiccioliti: array (n, 48, 48, 3)."""
    x, y, w, h = rect
    raw = subprocess.run([tool("ffmpeg"), "-v", "error", "-skip_frame", "noref", "-ss", f"{a:.3f}", "-t", f"{length:.3f}", "-i", str(path), "-vf",
                          f"fps={fps},crop={w}:{h}:{x}:{y},scale=48:48:flags=area,format=rgb24", "-f", "rawvideo", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8)[:len(raw) // 6912 * 6912].reshape(-1, 48, 48, 3).astype(np.float32)


def result_bar(f):
    """La mappa del risultato si riconosce dalla barra viola in basso al centro della pagina di gioco.
    Sopra la barra c'è la mappa: se anche lì è viola è un'ombra sulla strada o un'altra pagina."""
    r, g, b = (f[:, 38:, 13:35, k] for k in range(3))
    purple = (b > r + 18) & (b > g + 25) & (b < 150) & (r < 90) & (g < 80)
    return (purple[:, 6:].mean((1, 2)) > .06) & (purple[:, :5].mean((1, 2)) < .07)


def loading(f):
    """Schermata di caricamento: scura, uniforme e tendente al blu."""
    grey = f.mean(3).reshape(len(f), -1)
    return np.array([g.mean() < 50 and g.std() < 13 and x[..., 2].mean() > x[..., 0].mean() + 8 for g, x in zip(grey, f)], bool)


def still_edge(f):
    """Dove il riquadro del gioco resta fermo per tutta la registrazione: lì non c'è la pagina ma la barra del browser o un bordo nero. '' se è a posto."""
    if len(f) < 30:
        return ""
    move = f.mean(3).std(0)
    edges = {"in alto": move[0], "in basso": move[-1], "a sinistra": move[:, 0], "a destra": move[:, -1]}
    return ", ".join(k for k, v in edges.items() if np.median(v) < 2)


def runs(flags, fps, join_s=0.0):
    """[(inizio, fine)] in secondi dei tratti veri; unisce quelli separati da meno di join_s."""
    edge = np.flatnonzero(np.diff(np.r_[False, flags, False].astype(int)))
    out = []
    for a, b in zip(edge[::2] / fps, edge[1::2] / fps):
        if out and a - out[-1][1] <= join_s:
            out[-1] = out[-1][0], float(b)
        else:
            out.append((float(a), float(b)))
    return out


def whole(path, rect, duration, fps=10, chunk=15):
    """Il riquadro del gioco per tutta la registrazione, rimpicciolito come in grab()."""
    with ThreadPoolExecutor(4) as pool:  # pezzi separati: ffmpeg da solo non usa tutto il processore
        return np.concatenate(list(pool.map(lambda a: grab(path, rect, a, min(chunk, duration - a), fps), np.arange(0, duration - .2, chunk))))


def find_rounds(f, fps=10, stays_s=1.5):
    """[(inizio, risultato, fine)]: strada caricata, mappa del risultato, caricamento dopo (per l'ultimo round, fine della mappa).
    La barra del risultato resta fino al caricamento: così non si confonde con un oggetto viola o blu inquadrato per strada."""
    waits = [w for w in runs(loading(f), fps) if w[1] - w[0] >= .2]
    rounds, last = [], 0.0
    for a, b in runs(result_bar(f), fps, join_s=.5):
        end = next((x for x, _ in waits if x > a), None)
        if b - a < (.3 if end else 1) or (end and end - b > 1 and b - a < stays_s) or (rounds and a < rounds[-1][2]):
            continue
        rounds.append((next((y for x, y in waits if x >= last - .2 and y < a), last), a, end or b))
        last = end or b
    return rounds


# ---------------------------------------------------------------- Frasi e punti di taglio

def quiet_edges(db, limit, a, b, before, after, near=2, pause=5):
    """Dove tagliare prima della prima parola e dopo l'ultima, con le stesse regole di verify.py. None se la voce è attaccata alla vicina."""
    calm = lambda i: db[max(0, i - near):i + near].min(initial=99) <= limit
    i, first = round(a / HOP), max(0, round(max(before, a - .4) / HOP))
    start = next((k for k in range(i, first - 1, -1) if calm(k)), None)
    j, last = round(b / HOP), min(len(db), round(min(after, b + .6) / HOP))
    end = next((k for k in range(j, last + 1) if calm(k) and not (db[k:k + pause] > limit + 3).any()), None)
    return start and round(max(before, start * HOP - .04), 2), end and round(min(after, end * HOP + .02), 2)


def phrases(words, gap_s=.45, longest=24):
    out = []
    for w in words:
        g = out[-1] if out else None
        if not g or w["start"] - g[-1]["end"] > gap_s or g[-1]["word"][-1:] in ".!?…" or len(g) >= longest:
            out.append([w])
        else:
            g.append(w)
    return out


def speech(words, wav):
    """[(inizio, righe)], una voce per frase: punti di taglio e testo, poi ogni parola con il suo secondo e le pause in cui si può tagliare.
    Segnala pause lunghe e voce che la trascrizione non ha scritto."""
    x, n = read_wav(wav), int(16000 * HOP)
    db = 20 * np.log10(np.sqrt((x[:len(x) // n * n].reshape(-1, n) ** 2).mean(1)) + 1e-6)
    top, groups, out, prev = np.percentile(db, 90), phrases(words), [], None
    level = lambda g: np.percentile(db[round(g[0]["start"] / HOP):round(g[-1]["end"] / HOP) + 5], 90)
    usual = np.median([level(g) for g in groups]) if groups else 0
    for q, g in enumerate(groups):
        lines, first = [], g[0]["start"]
        before = groups[q - 1][-1]["end"] if q else 0.0
        after = groups[q + 1][0]["start"] if q + 1 < len(groups) else len(db) * HOP
        if prev is not None and first - prev >= 1:
            noise = [k for k in range(round((prev + .15) / HOP), min(len(db), round((first - .15) / HOP))) if db[k] > top - 14]
            lines.append(f"      ({first - prev:.1f}s senza parole" + (f", ma si sente la voce intorno a {noise[len(noise) // 2] * HOP:.1f}" if len(noise) * HOP > .2 else "") + ")")
        s, e = quiet_edges(db, top - 20, first, g[-1]["end"], before, after)
        tone = level(g) - usual
        lines.append(f"{f'{s:.2f}' if s is not None else f'~{first:.2f}'}-{f'{e:.2f}' if e is not None else '~' + format(g[-1]['end'], '.2f')}  {' '.join(w['word'] for w in g)}"
                     + (" [forte]" if tone >= 6 else " [a bassa voce]" if tone <= -6 else ""))
        words_line = f"      {g[0]['i']}:"
        for w, nxt in zip(g, [*g[1:], None]):
            words_line += f" {w['word']} {w['start']:.2f}"
            if nxt:
                a = w["start"] + .06
                quiet = max(runs(db[round(a / HOP):round(nxt["start"] / HOP) + 2] <= top - 18, 1 / HOP), key=lambda r: r[1] - r[0], default=(0, 0))
                if quiet[1] - quiet[0] >= .1:
                    words_line += f" |{round(a / HOP) * HOP + quiet[0]:.2f}-{round(a / HOP) * HOP + quiet[1] - .02:.2f}|"
        out.append((first, [*lines, words_line]))
        prev = g[-1]["end"]
    return out


# ---------------------------------------------------------------- Immagine dei round

def picture(path, rect, rounds, out, sid="", cell=380, per_page=3):
    """Una riga per round: inizio, metà, punto sulla mappa, risultato con il punteggio ingrandito."""
    x, y, w, h = rect
    ch, strip, font = round(cell * h / w), 74, ImageFont.truetype(str(FONTS / "Montserrat-ExtraBold.ttf"), 20)
    full = lambda t, box, size: Image.frombytes("RGB", size, subprocess.run(
        [tool("ffmpeg"), "-v", "error", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1", "-vf",
         f"crop={box[2]}:{box[3]}:{box[0]}:{box[1]},scale={size[0]}:{size[1]}:flags=lanczos,format=rgb24", "-f", "rawvideo", "-"], capture_output=True).stdout)
    bar = (x + round(w * .24) // 2 * 2, y + round(h * .925) // 2 * 2, round(w * .52) // 2 * 2, round(h * .07) // 2 * 2)
    jobs = []
    for a, t, b in rounds:
        done = min(t + 2.2, b - .15)
        jobs += [(q, rect, (cell, ch)) for q in (a + .6, (a + t) / 2, max(a, t - .8), done)] + [(done, bar, (cell * 2, strip))]
    with ThreadPoolExecutor(6) as pool:
        pics = list(pool.map(lambda j: full(*j), jobs))
    made = []
    for p in range(0, len(rounds), per_page):
        rows = range(p, min(p + per_page, len(rounds)))
        page = Image.new("RGB", (cell * 4 + 18, len(rows) * (ch + strip + 10)), "#202020")
        d = ImageDraw.Draw(page)
        for r, k in enumerate(rows):
            top = r * (ch + strip + 10)
            for c, name in enumerate(("inizio", "metà", "punto messo", "risultato")):
                page.paste(pics[k * 5 + c], (c * (cell + 6), top))
                label = f"R{k + 1} {name} {jobs[k * 5 + c][0]:.1f}s"
                d.rectangle((c * (cell + 6), top, c * (cell + 6) + d.textlength(label, font) + 14, top + 28), fill="black")
                d.text((c * (cell + 6) + 7, top + 2), label, "white", font)
            page.paste(pics[k * 5 + 4], (2 * (cell + 6), top + ch))
        f = out / f"round_{sid and sid + '_'}{p // per_page + 1}.png"
        page.save(f)
        made.append(f)
    return made


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--preset", required=True)
    ap.add_argument("--profile")
    a = ap.parse_args()
    pdir, preset = project_dir(a.project), load_preset(a.preset)
    profile = load_profile(a.preset, a.profile) if a.profile else None
    script, metrics = (load_json(pdir / "analysis" / f"{n}.json")["sources"] for n in ("transcript", "metrics"))
    region = game_region(preset, preset["draft"]["main_layout"])
    lines, images = ["Ogni frase: inizio-fine sono già punti di taglio puliti, per `start` ed `end` (~ = voce attaccata alla parola vicina, lì non tagliare).",
                     "Sotto: numero della prima parola (per `word_edits`), poi ogni parola con il secondo in cui inizia (per `source_time`); |12.34-12.50| = pausa in cui si può tagliare: chiudi al primo, riparti dal secondo.", ""], []
    for sid, m in metrics.items():
        path, wav, rounds = ROOT / m["file"], pdir / "analysis" / f"{sid}.wav", []
        said = speech(script[sid]["words"], wav) if wav.is_file() else []
        lines.append(f"=== {sid}: {m['duration']:.1f}s, {m['width']}x{m['height']}")
        if (preset.get("effects") or {}).get("max_empty_s") is not None and region and (profile or region == "frame"):
            rect = region_rect(region, profile, m)
            page = whole(path, rect, m["duration"])
            rounds = find_rounds(page)
            if edge := still_edge(page):
                lines.append(f"ERRORE: nel riquadro del gioco si vede la barra del browser o un bordo nero ({edge}). Ricalibra l'inquadratura prima di tagliare.")
        titles = []  # (secondo, titolo): si infilano tra le frasi
        for k, (s, t, e) in enumerate(rounds, 1):
            titles += [(s - .3, f"-- ROUND {k}: strada da {s:.1f}, risultato a {t:.1f}, finisce a {e:.1f}"), (t, f"   risultato del round {k}, a {t:.1f}:")]
        if rounds and m["duration"] - rounds[-1][2] > 1:
            titles.append((rounds[-1][2], f"-- DOPO L'ULTIMO ROUND, da {rounds[-1][2]:.1f}"))
        for _, block in sorted([*((t, [x]) for t, x in titles), *said], key=lambda b: b[0]):
            lines += block
        if rounds:
            (pdir / "look").mkdir(exist_ok=True)
            images += picture(path, rect, rounds, pdir / "look", sid if len(metrics) > 1 else "")
    text = "\n".join(lines) + "\n"
    (pdir / "analysis" / "scheda.txt").write_text(text, encoding="utf-8")
    print(text + ("Immagini da aprire, una riga per round (inizio, metà, punto messo, risultato): " + ", ".join(rel(f) for f in images) if images
                  else "Nessun round riconosciuto: guarda la registrazione con look.py"))


if __name__ == "__main__":
    cli(main)
