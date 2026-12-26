"""Pagina per rivedere un video e segnare le correzioni con un clic, uguale per tutti gli stili.

  python Programma/revisione.py NOME [--video Progetti/NOME/finale/parte2.mp4]      senza --video il più recente tra bozza e finali

Crea "Progetti/NOME/Rivedi VIDEO.html": si apre con un doppio clic, senza server. L'utente guarda, preme un pulsante quando vede qualcosa,
poi "Copia le note" e incolla in chat: una riga per nota, con clip, secondo nella clip sorgente e secondo nel video. "Effetto qui" chiede un effetto
in quel punto: `effetto` dice quale, `nota` cosa deve mostrare. Rifatta a ogni video nuovo, sostituisce la pagina di prima.
In rosso le clip dubbie, se c'è Progetti/NOME/dubbi.json: {"id della clip": "motivo", ...}.
"""
import argparse
import json
from pathlib import Path
from urllib.parse import quote

from common import PROGRAM, StudioError, cli, load_json, load_plan, probe, project_dir, rel


def newest(pdir):
    found = [f for f in (*(pdir / "finale").glob("*.mp4"), pdir / "File di lavoro" / "bozza" / "bozza.mp4") if f.is_file()]
    if not found:
        raise StudioError(f"nessun video in {rel(pdir)}: prima il render, oppure indica --video")
    return max(found, key=lambda f: f.stat().st_mtime)


def segments(name, pdir, video, fps):
    """Cosa c'è in ogni secondo del video, e il file da cui viene. Se il video nasce da una griglia di clip in secondi si legge quella, altrimenti il piano."""
    grids = [pdir / f"{video.stem}.json", *([pdir / "griglia.json"] if video.stem == name else [])]
    for f in grids:
        g = load_json(f) if f.is_file() else {}
        if "cartella" in g:
            out, n = [], 0
            for c in g["clip"]:
                k = round((c["a"] - c["da"]) * fps)
                out.append({"id": c["id"], "t0": n / fps, "d": k / fps, "da": c["da"], "vel": 1})
                n += k
            return out, f
    if not (pdir / "edit_plan.json").is_file():
        raise StudioError(f"non so quali clip ci sono in {video.name}: manca {rel(grids[0])} o edit_plan.json")
    return [{"id": s["id"], "t0": s["t0"], "d": s["duration"], "da": s["start"], "vel": s["speed"]} for s in load_plan(name)["timeline"]], pdir / "edit_plan.json"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--video")
    a = ap.parse_args()
    pdir = project_dir(a.project)
    video = Path(a.video).resolve() if a.video else newest(pdir)
    if not video.is_file():
        raise StudioError(f"video mancante: {a.video}")
    if not video.is_relative_to(pdir):
        raise StudioError(f"il video deve stare in {rel(pdir)}")
    info = probe(video)
    segs, origin = segments(a.project, pdir, video, info["fps_avg"])
    end = segs[-1]["t0"] + segs[-1]["d"]
    if abs(end - info["duration"]) > .5:  # con una mappa sbagliata ogni nota finirebbe sulla clip sbagliata
        raise StudioError(f"{rel(origin)} dura {end:.1f}s e {video.name} {info['duration']:.1f}s: il piano è cambiato dopo il render, rifallo")
    doubts = load_json(pdir / "dubbi.json") if (pdir / "dubbi.json").is_file() else {}
    segs = [{**{k: round(v, 3) if isinstance(v, float) else v for k, v in s.items()}, "dubbio": doubts.get(s["id"], "")} for s in segs]
    st = video.stat()
    data = {"video": rel(video), "nome": video.name, "url": quote(video.relative_to(pdir).as_posix()), "durata": info["duration"], "fps": info["fps_avg"],
            "chiave": f"{rel(video)}|{st.st_size}|{int(st.st_mtime)}", "clip": segs}  # un video rifatto riparte senza le note vecchie
    page = pdir / f"Rivedi {video.stem}.html"
    text = (PROGRAM / "revisione.html").read_text(encoding="utf-8")
    page.write_text(text.replace("/*DATI*/null", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")), encoding="utf-8")
    print(f"{page}\n{len(segs)} clip, {sum(bool(s['dubbio']) for s in segs)} dubbie, {info['duration']:.0f}s. Si apre con un doppio clic.")


if __name__ == "__main__":
    cli(main)
