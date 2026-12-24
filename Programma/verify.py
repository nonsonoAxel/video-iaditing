"""Controlli oggettivi sull'export: formato, durate A/V, volume, e sync ritrascrivendo il risultato.

  python Programma/verify.py NOME
  python Programma/verify.py NOME --cuts      tagli sulla voce ed effetti fuori posto: pochi secondi, prima del render
"""
import argparse
import difflib
import re
import statistics
import subprocess
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from analyze import extract_wav, read_wav, tighten, transcribe
from common import LIBRARY, cli, effect_duration, expand_effects, ffmpeg, final_video, load_json, load_plan, probe, project_dir, region_rect, resolve_anchor, tool, work_dir
from subs import group, norm, timeline_words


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


def source_time(p, segment, t):
    s = next(s for s in p["timeline"] if s["id"] == segment)
    return s["start"] + (t - s["t0"]) * s["speed"]


def screens(p, fps=10, before_s=6.0):
    """Guarda la parte di gioco di ogni pezzo. Restituisce {id: fotogrammi di caricamento} e [(sorgente, secondo)] in cui compare la mappa
    del risultato, riconosciuta dalla barra viola in basso al centro della pagina di gioco."""
    main_layout = (p["design"].get("draft") or {}).get("main_layout")

    def grab(s, a, length):
        src = p["sources"][s["source"]]
        r = next(r["region"] for r in p["preset"]["layouts"][s["layout"]]["regions"] if r["region"] != "facecam")
        x, y, w, h = region_rect(r, p["profile"], src)
        raw = subprocess.run([tool("ffmpeg"), "-v", "error", "-ss", f"{a:.3f}", "-t", f"{length:.3f}", "-i", str(src["path"]), "-vf",
                              f"fps={fps},crop={w}:{h}:{x}:{y},scale=48:48:flags=area,format=rgb24", "-f", "rawvideo", "-"], capture_output=True).stdout
        return np.frombuffer(raw, np.uint8)[:len(raw) // 6912 * 6912].reshape(-1, 48, 48, 3).astype(np.float32)

    def bar(f):
        r, g, b = (f[:, 44:, 13:35, k] for k in range(3))
        return ((b > r + 18) & (b > g + 25) & (b < 150) & (r < 90) & (g < 80)).mean((1, 2)) > .1

    def scan(s):
        if all(r["region"] == "facecam" for r in p["preset"]["layouts"][s["layout"]]["regions"]):
            return s["id"], [], []
        f = grab(s, s["start"], s["src_len"])
        grey = f.mean(3).reshape(len(f), -1)
        dark = [i for i, g in enumerate(grey) if g.mean() < 50 and g.std() < 9 and f[i, ..., 2].mean() > f[i, ..., 0].mean() + 8]
        if s["layout"] != main_layout or not len(f):
            return s["id"], dark, []
        on, t0 = bar(f), s["start"]
        if on[0]:  # il pezzo parte a risultato già comparso: si guarda indietro
            t0 = max(0.0, s["start"] - before_s)
            on = np.concatenate([bar(grab(s, t0, s["start"] - t0)), on])
        return s["id"], dark, [(s["source"], t0 + k / fps) for k in range(1, len(on) - 1) if on[k] and on[k + 1] and not on[k - 1]]

    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(scan, p["timeline"]))
    shown = []
    for r in sorted(r for row in rows for r in row[2]):
        if not shown or shown[-1][0] != r[0] or r[1] - shown[-1][1] > 1:
            shown.append(r)
    return {i: dark for i, dark, _ in rows}, shown


def hidden_guess(p, shown, before_s=1.5, min_s=.4):
    """Risultati a cui si arriva senza aver visto il punto messo sulla mappa."""
    found = []
    for source, t in shown:
        mine = [s for s in p["timeline"] if s["source"] == source]
        if sum(max(0.0, min(t, s["start"] + s["src_len"]) - max(t - before_s, s["start"])) for s in mine) < min_s:
            s = next(s for s in mine if s["start"] + s["src_len"] > t)
            found.append(f"{s['id']} (nel video {s['t0']:.1f}s): si vede il risultato ma non dove mette il punto; "
                         f"aggiungi prima la scelta sulla mappa, sorgente {t - 1.8:.2f}-{t:.2f}s, con la sua frase se c'è")
    return found


def dead_air(p, words, shown, max_s, opening_s=2.0, before_s=2.0, after_s=3.0, ending_s=3.0, new_round_s=20):
    """Tratti senza una parola a schermo più lunghi di max_s. Non conta il tempo intorno a un risultato né la webcam a tutto schermo;
    a inizio round ce n'è opening_s in più, in coda al video fino a ending_s."""
    tl, layouts, found, openings, last = p["timeline"], p["preset"]["layouts"], [], [], float("-inf")
    game = lambda s: any(r["region"] != "facecam" for r in layouts[s["layout"]]["regions"])
    for q, s in zip([None, *tl], tl):  # primo pezzo di ogni round
        if game(s) and (q is None or q["source"] != s["source"] or not 0 <= s["start"] - q["start"] - q["src_len"] < new_round_s or (q["layout"] != s["layout"] and game(q))
                        or any(src == s["source"] and last < t < s["start"] - 1 for src, t in shown)):
            openings.append(s["t0"])
            last = s["start"]
    said = [w for w in words if w["text"]]
    if not said:
        return []
    for a, b in [(0.0, said[0]["start"]), *((w["end"], n["start"]) for w, n in zip(said, said[1:])), (said[-1]["end"], p["duration"])]:
        limit = ending_s if b == p["duration"] else max_s + (opening_s if any(a - .05 <= t <= b for t in openings) else 0)
        if b - a < limit:
            continue
        inside = [s for s in tl if s["t0"] < b - .02 and s["t0"] + s["duration"] > a + .02]
        real = [(s, max(a, s["t0"]) - s["t0"], min(b, s["t0"] + s["duration"]) - s["t0"]) for s in inside]
        real = [(s, s["start"] + x * s["speed"], s["start"] + y * s["speed"]) for s, x, y in real]
        waiting = sum(max(0.0, min(y, t + after_s) - max(x, t - before_s)) / s["speed"] for s, x, y in real for src, t in shown if src == s["source"] and game(s))
        waiting += sum((y - x) / s["speed"] for s, x, y in real if not game(s))
        if b - a - waiting < limit:
            continue
        where = ", ".join(f"{s['id']} sorgente {x:.2f}-{y:.2f}s" for s, x, y in real)
        found.append(f"{b - a:.1f}s senza parole a {a:.1f}s nel video ({where}): taglialo")
    return found


def wordless(p, pdir, words, shown=(), min_s=.22, margin_s=.14, empty_s=.5):
    """Vuoti nel parlato: voce che la trascrizione non ha scritto ("ehm", sospiri) e tempo morto tra una parola e la dopo. Solo un avviso.
    Whisper allunga la parola fino a coprire "ehm" e pause: conta quanto manca all'inizio della successiva, tolto il tempo per dirla."""
    hop, found, cache = .02, [], {}
    for s in p["timeline"]:
        wav = pdir / "analysis" / f"{s['source']}.wav"
        if s.get("captions") is False or not wav.is_file():
            continue
        if s["source"] not in cache:
            x, n = read_wav(wav), int(16000 * hop)
            db = 20 * np.log10(np.sqrt((x[:len(x) // n * n].reshape(-1, n) ** 2).mean(1)) + 1e-6)
            cache[s["source"]] = db, np.percentile(db, 90) - 14
        db, limit = cache[s["source"]]
        mine = [(w["start"], w["end"]) for w in words if w["segment"] == s["id"]]
        run = 0
        for i in range(round(s["start"] / hop), round((s["start"] + s["src_len"]) / hop) + 1):
            t = s["t0"] + (i * hop - s["start"]) / s["speed"]
            loud = i < len(db) and db[i] > limit and t < s["t0"] + s["duration"] and not any(a - margin_s < t < b + margin_s for a, b in mine)
            if loud:
                run += 1
                continue
            if run * hop >= min_s:
                found.append(f"{s['id']}: sorgente {(i - run) * hop:.2f}-{i * hop:.2f}s (nel video {t - run * hop / s['speed']:.1f}s)")
            run = 0
    for w, n in zip(words, words[1:]):
        empty = n["start"] - w["start"] - .2 - .08 * len(norm(w["raw"]))
        if n["segment"] == w["segment"] and empty >= empty_s:
            a, b = (source_time(p, w["segment"], x["start"]) for x in (w, n))
            source = next(s["source"] for s in p["timeline"] if s["id"] == w["segment"])
            if any(src == source and a < t + 1 and b > t - 3 for src, t in shown):  # attesa del risultato
                continue
            found.append(f"{w['segment']}: {empty:.1f}s vuoti tra '{w['raw'].strip()}' ({a:.2f}s in sorgente) e '{n['raw'].strip()}' ({b:.2f}s), nel video {w['start']:.1f}s")
    return found


def countries(words, codes=load_json(LIBRARY / "paesi.json")):
    """[(parola, codice)] per ogni paese, popolo o lingua nominati."""
    def code(t):
        return next((c for c, names in codes.items() for n in names if (t.startswith(n[:-1]) if n[-1] == "*" else t == n)), None)
    return [(w, c) for w, n in zip(words, [*words[1:], {"text": ""}]) if (c := code(norm(w["text"])) or code(norm(w["text"] + n["text"])))]


def flags_on_words(p, words, cfg, early_s=.7, late_s=.4, near_s=4.0):
    """Bandiere lontane dalla parola che nomina il paese (errori) ed elenchi di tre paesi senza `flags` (avvisi)."""
    named, wrong, missing, shown = countries(words), [], [], []
    for i, e in enumerate(p["plan"].get("effects") or []):
        if e["type"] not in ("flag", "flags"):
            continue
        t = resolve_anchor(e["anchor"], p["timeline"], f"effects[{i}]")
        d = {**cfg.get("defaults", {}).get(e["type"], {}), **e}
        codes = e.get("codes") or [e["code"]]
        for c, q in zip(codes, e.get("delays") or [.35 * k for k in range(len(codes))]):
            shown.append((c, t + q))
            w = min((w for w, k in named if k == c), key=lambda w: abs(w["start"] - t - q), default=None)
            if d["panel"] == "game" and w and abs(w["start"] - t - q) < near_s and not w["start"] - early_s <= t + q <= max(w["start"] + late_s, w["end"]):
                wrong.append(f"effects[{i}] bandiera '{c}': appare a {t + q:.1f}s ma '{w['text']}' è detto a {w['start']:.1f}s; "
                             f"in sorgente la parola inizia a {source_time(p, w['segment'], w['start']):.2f}s")
    k, place = 0, {id(w): i for i, w in enumerate(words)}
    while k < len(named):
        run = [named[k]]
        while k + len(run) < len(named) and place[id(named[k + len(run)][0])] - place[id(run[-1][0])] <= 2:  # al massimo "o", "e" in mezzo
            run.append(named[k + len(run)])
        k += len(run)
        first, codes = run[0][0], list(dict.fromkeys(c for _, c in run))
        if len(codes) >= 3 and sum(any(c == x and abs(w["start"] - t) < 1 for x, t in shown) for w, c in run) < 3:
            at = [next(w["start"] for w, c in run if c == x) - first["start"] for x in codes]
            missing.append(f"nel video {first['start']:.1f}s ({', '.join(w['text'].strip('.,?!') for w, _ in run)}): "
                           f'{{"type": "flags", "anchor": {{"source": "{next(s["source"] for s in p["timeline"] if s["id"] == first["segment"])}", '
                           f'"source_time": {source_time(p, first["segment"], first["start"]):.2f}}}, "codes": {str(codes).replace(chr(39), chr(34))}, "delays": {[round(x, 2) for x in at]}}}')
    return wrong, missing


def empty_screens(p, loading, max_s, after_s=1.0, same_round_s=15, fps=10):
    """Caricamenti nella parte di gioco: più lunghi di max_s, o seguiti nello stesso pezzo dal round dopo.
    Un attimo del round dopo va bene solo se il montaggio prosegue proprio in quel round."""
    following, found = dict(zip((s["id"] for s in p["timeline"]), p["timeline"][1:])), []
    for s in p["timeline"]:
        dark = loading[s["id"]]
        if not dark:
            continue
        at = f"{s['id']} (nel video {s['t0'] + dark[0] / fps / s['speed']:.1f}s, sorgente {s['start'] + dark[0] / fps:.1f}s)"
        after, n = s["src_len"] - (dark[-1] + 1) / fps, following.get(s["id"])
        goes_on = n and n["source"] == s["source"] and 0 <= n["start"] - s["start"] - s["src_len"] < same_round_s
        if len(dark) / fps > max_s + .05:
            found.append(f"{at}: {len(dark) / fps:.1f}s di schermata di caricamento, accorciala")
        elif after > .05 and not goes_on:
            found.append(f"{at}: alla fine si vede per {after:.1f}s un round che non è nel video; chiudi il pezzo entro {s['start'] + dark[-1] / fps:.2f}s"
                         + (", oppure metti la reazione in un pezzo suo con layout 'faccia'" if "faccia" in p["preset"]["layouts"] else ""))
        elif dark[0] / fps > .5 and after > after_s:
            found.append(f"{at}: il pezzo passa dal risultato al round dopo; chiudilo dopo la reazione e fai partire il round nuovo in un pezzo suo")
    return found


def misplaced(p, words):
    """Scritte e immagini sopra i sottotitoli, sfocature troppo lunghe, effetti che lo stile evita, frasi spezzate da un cambio di layout."""
    design, tl, found = p["design"], p["timeline"], []
    st, cfg = design["subtitles"], design.get("effects") or {}
    lines = []
    for g, a, b in group(words, st):
        rows = 1 + len(" ".join(w["text"] for w in g)) // (st.get("line_chars", 1e9) + 1)
        half = (rows - 1) * st.get("line_height", st["size"]) / 2 + st["size"] * .4
        y = design["layouts"][g[0]["layout"]]["subtitle_y"]
        lines.append((a, b, y - half, y + half, " ".join(w["text"] for w in g)))
    zooms = [e for e in p["plan"].get("effects") or [] if e["type"] in ("zoom", "reveal") and e["type"] not in cfg.get("avoid", [])]
    if len(zooms) > cfg.get("max_zooms", 1e9):
        found.append(f"{len(zooms)} zoom, massimo {cfg['max_zooms']}: tieni solo il 'reveal' sullo sbaglio clamoroso")
    if "zoom" in cfg.get("avoid", []):
        found += [f"{s['id']} (nel video {s['t0']:.1f}s): lo stile non vuole 'zoom' sul pezzo; per la reazione più forte usa layout 'faccia'" for s in tl if s.get("zoom")]
    full = [s["id"] for q, s in zip([None, *tl], tl) if s["layout"] == "faccia" and not (q and q["layout"] == "faccia")]
    if len(full) > cfg.get("max_faccia", 1e9):
        found.append(f"layout 'faccia' usato {len(full)} volte ({', '.join(full)}), massimo {cfg['max_faccia']}: tieni la reazione più forte")
    hits = [resolve_anchor(e["anchor"], tl, "flash") for e in p["plan"].get("effects") or [] if e["type"] in ("flash", "reveal")]

    def same_scene(a, b, end):  # un vuoto tolto nello stesso posto non cambia scena; il risultato del round sì, e lì c'è un lampo
        return a["source"] == b["source"] and -.05 < b["start"] - a["start"] - a["src_len"] < 5 and not any(b["t0"] - .1 < h < end for h in hits)

    for i, e, shift in expand_effects(p["plan"].get("effects"), cfg):
        source = p["plan"]["effects"][i]["type"]
        kind, what = e["type"], f"effects[{i}] {source}"
        d = {**cfg.get("defaults", {}).get(kind, {}), **e}
        t = max(0.0, resolve_anchor(e["anchor"], tl, what) + shift)
        end, at = min(p["duration"], t + effect_duration(d, "duration" in e)), f"{what} (nel video {t:.1f}s)"
        if source != "reveal" and end - t < cfg.get("min_s", {}).get(kind, 0) - .01:
            found.append(f"{at}: dura {end - t:.1f}s, minimo {cfg['min_s'][kind]}s; togli 'duration', o l'effetto se non c'è spazio")
        if source in cfg.get("avoid", []) or e.get("library_id") in cfg.get("avoid", []):
            found.append(f"{at}: lo stile non lo vuole, toglilo (salvo richiesta esplicita della persona)")
        if kind in ("text", "icon") and next(s["layout"] for s in reversed(tl) if t >= s["t0"] - 1e-6) in cfg.get("no_text_on", []):
            found.append(f"{at}: su questa inquadratura lo stile non vuole scritte, toglila")
        if d.get("dim") and end - t > cfg.get("max_dim_s", 1e9) + .01:
            found.append(f"{at}: sfoca per {end - t:.1f}s, massimo {cfg['max_dim_s']}s; se le parole sono lontane usa effetti singoli")
        if kind not in ("text", "flag", "flags", "icon"):
            continue
        k = next((k for k in reversed(range(len(tl))) if t >= tl[k]["t0"] - 1e-6), 0)
        seg, nxt = tl[k], tl[k + 1] if k + 1 < len(tl) else None
        while nxt and end - nxt["t0"] > .2 and same_scene(seg, nxt, end):
            seg, nxt = nxt, next((n for n in tl if n["t0"] > nxt["t0"]), None)
        if cfg.get("min_s") and d["panel"] == "game" and nxt and end - nxt["t0"] > .2:
            found.append(f"{at}: resta sullo schermo {end - nxt['t0']:.1f}s nella scena dopo; allunga '{seg['id']}' o togli l'effetto")
        other = next((n for n in tl[k + 1:] if n["layout"] != tl[k]["layout"]), None)
        if cfg.get("min_s") and d["panel"] == "cam" and other and end - other["t0"] > .15:
            found.append(f"{at}: resta {end - other['t0']:.1f}s sopra '{other['id']}', che ha un'altra inquadratura; anticipa l'effetto o allunga il pezzo prima")
        regions = design["layouts"][tl[k]["layout"]]["regions"]
        r = next((r for r in regions if (r["region"] == "facecam") == (d["panel"] == "cam")), regions[0])["dst"]
        half = d["size"] * .4 if kind == "text" else (215 if kind.startswith("flag") else 220) * d["scale"]
        y = r[1] + d["y"] * r[3]
        hit = next((s for a, b, y0, y1, s in lines if min(b, end) - max(a, t) > .15 and y + half > y0 and y - half < y1), None)
        if hit:
            found.append(f"{at}: copre il sottotitolo '{hit}', cambia 'y' o 'panel' oppure toglilo")
    for s, n in zip(tl, tl[1:]):
        if s["source"] != n["source"] or s["layout"] == n["layout"] or not -.05 < n["start"] - s["start"] - s["src_len"] < .3:
            continue
        a, b = [w for w in words if w["segment"] == s["id"] and w["text"]], [w for w in words if w["segment"] == n["id"] and w["text"]]
        if a and b and b[0]["start"] - a[-1]["end"] < .3 and a[-1]["text"][-1] not in ".!?…":
            found.append(f"{s['id']} -> {n['id']} (nel video {n['t0']:.1f}s): il cambio di layout spezza '{a[-1]['text']} {b[0]['text']}'")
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
    words = timeline_words(p, load_json(pdir / "analysis" / "transcript.json")["sources"])
    wrong = misplaced(p, words)
    cfg = p["design"].get("effects") or {}
    shown = []
    if cfg.get("max_empty_s") is not None:
        loading, shown = screens(p)
        wrong += empty_screens(p, loading, cfg["max_empty_s"]) + hidden_guess(p, shown)
    if cfg.get("max_silence_s"):
        wrong += dead_air(p, words, shown, cfg["max_silence_s"])
    late, lists = flags_on_words(p, words, cfg)
    wrong += late
    if noises := wordless(p, pdir, words, shown):
        print("AVVISO \"ehm\" e vuoti nel parlato: dividi il pezzo e saltali, salvo quando sullo schermo succede qualcosa\n  " + "\n  ".join(noises))
    if lists and cfg.get("list_flags"):
        print("AVVISO elenco di paesi senza bandiere: aggiungi\n  " + "\n  ".join(lists))
    print("ERRORE effetti e frasi da sistemare:\n  " + "\n  ".join(wrong) if wrong else "OK    effetti e sottotitoli non si disturbano")
    if a.cuts:
        return 1 if wrong else 0
    out, fps, failed = p["preset"]["output"], p["preset"]["output"]["fps"], list(wrong)

    def check(ok, label):
        print(("OK    " if ok else "ERRORE ") + label)
        if not ok:
            failed.append(label)

    folder = work_dir(a.project)
    master, clean = final_video(a.project), folder / "capcut_kit" / "clean.mp4"
    if p["plan"].get("effects"):  # il video da consegnare è quello con gli effetti
        check(master.is_file() and master.stat().st_mtime >= clean.stat().st_mtime, f"{master.name} aggiornato all'ultimo render")
        if len(failed) > len(wrong):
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
        if (folder / "capcut_kit" / "voice.wav").is_file():  # con la musica sotto le pause non si vedono: si guarda la sola voce
            extract_wav(folder / "capcut_kit" / "voice.wav", wav)
            got = tighten(got, read_wav(wav))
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
