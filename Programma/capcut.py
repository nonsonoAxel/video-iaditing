"""Revisione dei tagli in CapCut, prima di musica, sottotitoli ed effetti.

  python Programma/capcut.py NOME [VIDEO] --manda            crea il file da importare: solo le clip, in ordine, col loro audio
  python Programma/capcut.py NOME [VIDEO] --leggi [--prova]  rilegge il progetto CapCut e rimette i tagli nel piano; con --prova li dice soltanto
  python Programma/capcut.py NOME [VIDEO] --visti            si ferma se l'utente non ha ancora visto questi tagli in CapCut: lo chiama il montaggio

VIDEO serve solo agli stili con più video per progetto (parte1). Non serve aver montato niente: bastano i tagli in edit_plan.json. Uno stile che li tiene
in un file suo mette nella propria cartella `tagli.py`, con due funzioni:
  leggi(pdir, video)            -> None se il progetto non è suo, altrimenti {scelte: file, fps, clip: [{id, file, da, a}]}
  rimetti(pdir, video, pezzi)   -> ({file: contenuto}, [avvisi]); pezzi = [{id, da?, a?}] nell'ordine nuovo, senza `da` o `a` se non sono cambiati
Accorciare, allungare, togliere, dividere e spostare tornano nel piano da soli; clip aggiunte e testi
scritti sulla timeline (richieste: "qui uno zoom") sono stampati per l'IA. Si può rileggere più volte, finché il piano non cambia.
Il passaggio è obbligatorio: --leggi annota in Progetti/NOME/tagli_visti.json cosa è passato da CapCut, anche se l'utente non ha cambiato niente.
I progetti di CapCut si leggono soltanto, mai scritti: draft_content.json è testo in chiaro (CapCut 10).
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

os.environ["MONTA_BOZZA"] = "1"  # prima di importare common: qui si lavora in piccolo, come nelle bozze
import subs  # noqa: E402
import timeline  # noqa: E402
from common import CAPCUT, PROJECTS, STYLES, StudioError, cli, load_json, load_plan, probe, project_dir, resolve_anchor, save_json  # noqa: E402

SPARE = 6.0  # secondi in più per lato quando il pezzo va prima composto (gioco e webcam)
norm = lambda p: os.path.normcase(os.path.normpath(str(p)))
clock = lambda t: f"{int(t // 60)}:{t % 60:04.1f}"
home = lambda name, video: PROJECTS / name / "File di lavoro" / "capcut" / (video or name)


def compact(x, pad=""):
    """JSON che si legge a colpo d'occhio: ogni voce che ci sta va su una riga sola."""
    line = json.dumps(x, ensure_ascii=False)
    if len(line) + len(pad) <= 150 or not isinstance(x, (dict, list)) or not x:
        return line
    rows = [f"{pad} {json.dumps(k, ensure_ascii=False)}: {compact(v, pad + ' ')}" for k, v in x.items()] if isinstance(x, dict) else [f"{pad} {compact(v, pad + ' ')}" for v in x]
    a, b = "{}" if isinstance(x, dict) else "[]"
    return a + "\n" + ",\n".join(rows) + f"\n{pad}{b}"


class FromPlan:
    """I tagli di edit_plan.json."""

    def __init__(self, name, pdir):
        self.name, self.files, self.p = name, [pdir / "edit_plan.json"], load_plan(name)
        self.out = self.p["preset"]["output"]

    def clips(self, folder):
        p, media = self.p, folder / "media"
        shutil.rmtree(media, ignore_errors=True)
        media.mkdir(parents=True)
        p["build"], timeline.MARGIN = subs.build(self.name, p), SPARE
        rows = timeline.clips_base(p, media)
        return rows, [{"id": s["id"], "file": str(r["file"]), "zero": s["start"] - r["inn"] / self.out["fps"] * s["speed"], "vel": s["speed"], "da": s["start"], "a": s["start"] + s["src_len"]}
                      for r, s in zip(rows, p["timeline"])]

    def pieces(self):
        return [[Path(self.p["sources"][s["source"]]["path"]).name, s["start"], s["start"] + s["src_len"], s["id"]] for s in self.p["timeline"]]

    def put(self, pieces):
        """I pezzi nell'ordine nuovo. Gli effetti già messi restano sul loro istante della sorgente, o se ne vanno con il pezzo tolto."""
        plan, fps, notes, seen, line, t = json.loads(json.dumps(self.p["plan"])), self.out["fps"], [], {}, [], 0.0
        by, segments = {s["id"]: s for s in plan["segments"]}, []
        for x in pieces:
            old, n = by[x["id"]], seen.get(x["id"], 0) + 1
            seen[x["id"]], s = n, dict(old)
            if n > 1:
                s = {k: v for k, v in old.items() if k not in ("title", "cards")} | {"id": f"{x['id']}{' bcdefghi'[n - 1]}"}
            s |= {"start": x.get("da", old["start"]), "end": x.get("a", old["end"])} | ({"speed": x["vel"]} if "vel" in x else {})
            speed, gone = s.get("speed", 1), (s["start"] - old["start"]) / s.get("speed", 1)
            if s.get("cards") and gone:
                s["cards"] = [{**c, "start": max(0, round(c["start"] - gone, 3)), "end": round(c["end"] - gone, 3)} for c in s["cards"] if c["end"] - gone > .2]
            segments.append(s)
            line.append({**s, "speed": speed, "t0": t, "duration": (s["end"] - s["start"]) / speed, "src_len": s["end"] - s["start"], "from": x["id"], "gone": gone})
            t += line[-1]["duration"]
        plan["segments"] = segments
        for kind in ("effects", "sfx", "overlays"):
            stay = []
            for e in plan.get(kind, []):
                a, at = e["anchor"], None
                if "segment_id" in a:
                    for s in line:
                        if s["from"] == a["segment_id"] and 0 <= a["offset_s"] - s["gone"] < s["duration"]:
                            at = a["segment_id"], a["offset_s"] = s["id"], round(a["offset_s"] - s["gone"], 3)
                            break
                else:
                    try:
                        at = resolve_anchor(a, line, "")
                    except StudioError:
                        pass
                if at is None:
                    notes.append(f"{a.get('segment_id') or a['source']}: con il pezzo tolto se ne va anche {'un suono' if kind == 'sfx' else 'un effetto ' + e.get('type', '')}{': ' + e['text'] if e.get('text') else ''}.")
                else:
                    stay.append(e)
            if kind in plan:
                plan[kind] = stay
        return {self.files[0]: plan}, notes


class FromStyle:
    """I tagli di uno stile con passi propri: li tiene lui, nel suo file di scelte."""

    def __init__(self, hook, pdir, video, found):
        self.hook, self.pdir, self.video, self.found, self.files = hook, pdir, video, found, [found["scelte"]]
        self.out = {"fps": found["fps"], "width": 1920, "height": 1080}

    def clips(self, _):
        fps, at, rows, cuts = self.found["fps"], 0, [], []
        for c in self.found["clip"]:
            i, inn, n = probe(c["file"]), round(c["da"] * fps), round((c["a"] - c["da"]) * fps)
            rows.append(dict(file=c["file"], start=at, end=at + n, inn=inn, length=round(i["duration"] * fps), size=(i["width"], i["height"]), video=True, audio=True))
            cuts.append({"id": c["id"], "file": str(c["file"]), "zero": 0.0, "vel": 1, "da": inn / fps, "a": (inn + n) / fps})
            at += n
        return rows, cuts

    def pieces(self):
        return [[Path(c["file"]).name, c["da"], c["a"], c["id"]] for c in self.found["clip"]]

    def put(self, pieces):
        return self.hook.rimetti(self.pdir, self.video, pieces)


def source(name, video):
    pdir = project_dir(name)
    sys.dont_write_bytecode = True
    for i, f in enumerate(sorted(STYLES.glob("*/tagli.py"))):  # prima gli stili: chi ha un file suo scrive edit_plan.json da lì
        spec = importlib.util.spec_from_file_location(f"tagli_{i}", f)
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        if found := hook.leggi(pdir, video):
            return FromStyle(hook, pdir, video, found)
    if (pdir / "edit_plan.json").is_file():
        return FromPlan(name, pdir)
    raise StudioError(f"non trovo i tagli di {name}{' ' + video if video else ''}: serve edit_plan.json, o il file di scelte dello stile (e il nome del video, se sono più di uno)")


def stamp(files):
    return hashlib.sha1(b"".join(f.read_bytes() for f in files)).hexdigest()[:16]


def send(name, video):
    s, title = source(name, video), f"{video or name} - tagli"
    folder = home(name, video)
    folder.mkdir(parents=True, exist_ok=True)
    rows, cuts = s.clips(folder)
    fps, end = s.out["fps"], rows[-1]["end"]
    (folder / f"{title}.xml").write_text(timeline.xmeml(title, {"preset": {"output": s.out}, "duration": end / fps}, [rows], [rows]), encoding="utf-8")
    save_json(folder / "mandato.json", {"quando": time.time(), "piano": stamp(s.files), "fps": fps, "tagli": cuts, "visti": s.pieces()})
    print(f"{len(cuts)} clip, {clock(end / fps)}, {fps} fps\nDa importare in CapCut (Importa > Timeline): {(folder / f'{title}.xml').resolve()}")


def note(name, rows):
    """Aggiunge a tagli_visti.json i pezzi passati da CapCut: [file, da, a]."""
    f = project_dir(name) / "tagli_visti.json"
    old = load_json(f) if f.is_file() else []
    every = dict.fromkeys((r[0], round(r[1], 3), round(r[2], 3)) for r in [*old, *rows])
    replace(f, (compact([list(r) for r in every]) + "\n").encode("utf-8"))


def seen(name, video):
    """Un pezzo ritoccato dopo va bene; uno nuovo, o allungato di molto, deve ripassare da CapCut."""
    f, new = project_dir(name) / "tagli_visti.json", []
    known = load_json(f) if f.is_file() else []
    for file, a, b, i in source(name, video).pieces():
        at, unseen = a, b - a
        for lo, hi in sorted((lo, hi) for g, lo, hi in known if g == file):
            lo, hi = max(lo, at), min(hi, b)
            if hi > lo:
                at, unseen = hi, unseen - (hi - lo)
        if unseen > min(5, .9 * (b - a)):
            new.append(i)
    if new:
        raise StudioError(f"tagli mai visti in CapCut: {', '.join(new[:12])}{'...' if len(new) > 12 else ''}. Il passaggio è obbligatorio, anche con \"fai tu\": "
                          f"capcut.py {' '.join(filter(None, (name, video)))} --manda, aspetta che l'utente li guardi in CapCut, poi --leggi")
    print("Tagli già visti in CapCut.")


def written(material):
    """Il testo scritto dall'utente: JSON nelle versioni recenti, con marcature in quelle vecchie."""
    raw = material.get("content") or ""
    try:
        raw = json.loads(raw)["text"]
    except (ValueError, KeyError, TypeError):
        raw = re.sub(r"<[^>]*>", "", raw)
    return " ".join(raw.split())


def look(draft, ours):
    """(pezzi nostri in ordine, file estranei, testi). Se l'utente non ha sciolto il blocco importato, si guarda dentro."""
    mats = {m["id"]: m for k in ("videos", "audios", "texts") for m in draft["materials"].get(k, [])}
    found, texts = [], []
    for t in draft["tracks"]:
        for x in t["segments"]:
            m, src, dst = mats.get(x["material_id"], {}), x.get("source_timerange"), x["target_timerange"]
            if t["type"] == "text":
                texts.append((dst["start"] / 1e6, written(m)))
            elif t["type"] == "video" and src and m.get("path"):
                found.append({"file": norm(m["path"]), "da": src["start"] / 1e6, "a": (src["start"] + src["duration"]) / 1e6, "t0": dst["start"] / 1e6, "t1": (dst["start"] + dst["duration"]) / 1e6, "vel": x.get("speed") or 1})
    mine = sorted((x for x in found if x["file"] in ours), key=lambda x: x["t0"])
    if not mine:
        for d in draft["materials"].get("drafts", []):
            if isinstance(d.get("draft"), dict):
                mine, more, inner = look(d["draft"], ours)
                if mine:
                    return mine, more, texts + inner
    return mine, [x for x in found if x["file"] not in ours], texts


def find(ours, since):
    if not CAPCUT.is_file():
        raise StudioError("non trovo CapCut su questo PC: installalo (winget install ByteDance.CapCut) e aprilo una volta")
    for d in sorted(load_json(CAPCUT)["all_draft_store"], key=lambda d: -d.get("tm_draft_modified", 0)):
        if d.get("tm_draft_modified", 0) / 1e6 < since:  # salvato prima dell'invio: non c'entra e non si apre
            break
        f = Path(d["draft_fold_path"]) / "draft_content.json"
        if f.is_file() and (got := look(load_json(f), ours))[0]:
            return d["draft_name"], *got
    raise StudioError("nessun progetto CapCut con questi tagli: importa il file, chiudi il progetto (così lo salva) e riprova")


def compare(sent, mine):
    """I pezzi con il nome della clip da cui vengono, e la differenza a parole. Chi non è stato toccato non ha `da` e `a`: resta com'era, al millesimo."""
    near, cuts, pieces, said, count = 1.5 / sent["fps"], sent["tagli"], [], [], {}
    for x in mine:
        lo, hi = (lambda c: c["zero"] + x["da"] * c["vel"]), (lambda c: c["zero"] + x["a"] * c["vel"])
        c = max((c for c in cuts if norm(c["file"]) == x["file"]), key=lambda c: min(hi(c), c["a"]) - max(lo(c), c["da"]))  # stessa sorgente due volte: vince chi si sovrappone di più
        last = pieces[-1] if pieces else None
        if last and last["id"] == c["id"] and abs(lo(c) - last["a"]) < near and abs(x["t0"] - last["t1"]) < near and last["_v"] == x["vel"]:  # tagliata e lasciata intera
            last["a"], last["t1"] = round(hi(c), 3), x["t1"]
            continue
        pieces.append({"id": c["id"], "da": round(lo(c), 3), "a": round(hi(c), 3), "t0": x["t0"], "t1": x["t1"], "_v": x["vel"], **({"vel": round(x["vel"] * c["vel"], 3)} if abs(x["vel"] - 1) > .01 else {})})
        count.setdefault(c["id"], []).append(pieces[-1])
    for c in cuts:
        got = count.get(c["id"])
        if not got:
            said.append(f"{c['id']}: tolta")
        elif len(got) > 1:
            said.append(f"{c['id']}: divisa in {len(got)}, restano " + ", ".join(f"{x['da']:.1f}-{x['a']:.1f}" for x in got))
        else:
            for key, verb in (("da", "comincia"), ("a", "finisce")):
                if abs(d := got[0][key] - c[key]) > near * c["vel"]:
                    said.append(f"{c['id']}: {verb} {abs(d):.2f} s {'prima' if d < 0 else 'dopo'}")
                else:
                    del got[0][key]
        said += [f"{c['id']}: velocità {x['vel']:g}" for x in got or [] if "vel" in x]
    order, was = list(dict.fromkeys(x["id"] for x in pieces)), [c["id"] for c in cuts if c["id"] in count]
    if order != was:
        said.append("ordine nuovo: " + " ".join(order))
    return pieces, said


def replace(f, data):
    """Windows non lascia riscrivere un file nascosto: lo si sostituisce."""
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, f)


def read(name, video, trial):
    folder = home(name, video)
    if not (folder / "mandato.json").is_file():
        raise StudioError("questi tagli non sono ancora stati mandati in CapCut: prima --manda")
    sent, before = load_json(folder / "mandato.json"), folder / "piano di prima"
    title, mine, more, texts = find({norm(c["file"]) for c in sent["tagli"]}, sent["quando"])
    pieces, said = compare(sent, mine)
    s = source(name, video)
    now = stamp(s.files)
    if now not in (sent["piano"], sent.get("letto")):
        raise StudioError("il piano è cambiato dopo l'invio a CapCut: rimandalo con --manda")
    back = {f: f.read_bytes() for f in s.files}
    try:
        if now != sent["piano"]:  # l'utente ha continuato a tagliare: si riparte dal piano mandato
            for f in s.files:
                replace(f, (before / f.name).read_bytes())
            s = source(name, video)
        saved = apply(s, sent, folder, title, mine, more, texts, pieces, said, trial)
        if saved:
            note(name, [*sent.get("visti", []), *source(name, video).pieces(), *((Path(x["file"]).name, x["da"], x["a"]) for x in more)])
    except BaseException:
        saved = False
        raise
    finally:
        if not saved:
            for f, data in back.items():
                if f.read_bytes() != data:
                    replace(f, data)


def apply(s, sent, folder, title, mine, more, texts, pieces, said, trial):
    print(f"Progetto CapCut \"{title}\": {len(mine)} pezzi, {clock(mine[-1]['t1'])}\n  " + ("\n  ".join(said) or "nessun taglio cambiato"))
    files, notes = s.put(pieces)
    for n in notes:
        print("AVVISO " + n)
    for x in more:
        print(f"AGGIUNTA a {clock(x['t0'])}: {x['file']}, da {x['da']:.2f} a {x['a']:.2f}")
    for t, text in sorted(texts):
        x = next((x for x in pieces if x["t0"] <= t < x["t1"]), None)
        c = next((c for c in sent["tagli"] if x and c["id"] == x["id"]), None)
        print("RICHIESTA " + json.dumps({"video": clock(t), **({"clip": x["id"], "secondo_clip": round(x.get("da", c["da"]) + (t - x["t0"]) * x.get("vel", c["vel"]), 2)} if x else {}), "nota": text}, ensure_ascii=False))
    if trial:
        return False
    before = folder / "piano di prima"
    before.mkdir(exist_ok=True)
    for f in s.files:
        (before / f.name).write_bytes(f.read_bytes())
    for f, data in files.items():
        replace(f, (compact(data) + "\n").encode("utf-8"))
    save_json(folder / "mandato.json", {**sent, "piano": stamp([before / f.name for f in s.files]), "letto": stamp(s.files)})
    print("Tagli rimessi nel piano.")
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("video", nargs="?", default="")
    ap.add_argument("--manda", action="store_true")
    ap.add_argument("--leggi", action="store_true")
    ap.add_argument("--prova", action="store_true")
    ap.add_argument("--visti", action="store_true")
    a = ap.parse_args()
    if a.manda + a.leggi + a.visti != 1:
        ap.error("serve --manda, --leggi oppure --visti")
    if a.visti:
        return seen(a.project, a.video)
    send(a.project, a.video) if a.manda else read(a.project, a.video, a.prova)


if __name__ == "__main__":
    cli(main)
