"""Cartella di lavoro dell'utente: dove mette le registrazioni e dove trova i video finiti.

  python Programma/reel.py check                                  controlla programmi e cartella
  python Programma/reel.py setup --folder "D:/Video" [--clips "D:/Clip"]   cartella di lavoro e, se c'è, quella da cui copiare le clip
  python Programma/reel.py list [--from CARTELLA]                 progetti, ultime risposte, clip e canzoni: da lanciare a inizio chat
  python Programma/reel.py answers --set "dove=TikTok" "musica=la porto io"   ricorda le risposte, da riproporre la volta dopo
  python Programma/reel.py new NOME --video FILE [FILE...] [--music FILE]   prepara Progetti/NOME
  python Programma/reel.py deliver NOME                           copia video finito e progetto modificabile in "3 - Video pronti"
  python Programma/reel.py clean NOME                             a video consegnato cancella le copie delle clip, se gli originali ci sono ancora
  python Programma/reel.py restore NOME                           ricopia le clip dagli originali, per correggere un video già ripulito

FILE può essere il solo nome, se sta nella cartella giusta. Gli originali non vengono mai modificati né spostati.
"""
import argparse
import datetime
import re
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

from common import CAPCUT, PROGRAM, PROJECTS, ROOT, STYLES, VIDEO_EXT, StudioError, cli, ffmpeg, final_video, load_json, load_plan, probe, save_json, tool, work_dir

CONFIG = ROOT / "config.json"
IN, MUSIC, DONE = "1 - Da montare", "2 - Musica", "3 - Video pronti"
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".webm"}
PROJECT_HELP = """PER RITOCCARE IL VIDEO A MANO

Serve CapCut 10, Premiere o DaVinci Resolve. In CapCut:
1. Nuovo progetto. Nel pannello Dettagli premi Modifica e metti gli stessi fps del video.
2. Importa > Timeline, scegli il file .xml di questa cartella e trascinalo sulla timeline.
3. Tasto destro sul blocco > Annulla clip composta: si apre in tracce separate.

Tagli, voce, musica, sottotitoli ed effetti sono pezzi separati: spostali, accorciali o cancellali.
Non spostare e non rinominare questa cartella: il progetto cerca qui i suoi file.
"""
PIECES_HELP = """PER RITOCCARE IL VIDEO A MANO

Questo video usa titoli o effetti che un progetto già pronto non sa contenere: qui trovi i pezzi separati
da importare in CapCut, Premiere o DaVinci Resolve.
- segments: un file per ogni taglio, in ordine, con mezzo secondo in più prima e dopo
- clean.mp4: il montaggio intero senza scritte
- subs.srt: i sottotitoli
- file .wav: musica e voce separate
"""
LEGGIMI = f"""COME FUNZIONA

1. Metti i video in "{IN}". Se hai indicato una cartella da cui copiare le clip, non serve.
2. Se vuoi una canzone, mettila in "{MUSIC}".
3. Apri l'assistente nella cartella del programma e scrivi:
   monta il video nuovo
4. Trovi tutto in "{DONE}": il video finito e la cartella per correggerlo a mano in CapCut, Premiere o DaVinci.

I tuoi file originali non vengono mai modificati.
Non spostare e non rinominare le cartelle in "{DONE}" se le usi in CapCut.
"""


def folder():
    if not CONFIG.is_file():
        raise StudioError("configurazione iniziale mancante: segui PRIMA_CONFIGURAZIONE.md (reel.py setup --folder ...)")
    d = Path(load_json(CONFIG)["folder"])
    if not d.is_dir():
        raise StudioError(f"la cartella di lavoro {d} non c'è più: ripeti reel.py setup --folder ...")
    return d


def clips():
    """Cartella dell'utente da cui si copiano le clip (OBS, Segra, ShadowPlay...). None se le mette lui in IN."""
    d = load_json(CONFIG).get("clips")
    if d and not Path(d).is_dir():
        raise StudioError(f"la cartella delle clip {d} non c'è più: ripeti reel.py setup con --clips")
    return Path(d) if d else None


def done_dir():
    d = folder()
    old = d / "3 - Reel pronti"  # nome usato dalle prime versioni
    return old if old.is_dir() else d / DONE


def files(d, ext):
    return sorted((f for f in d.iterdir() if f.is_file() and f.suffix.lower() in ext), key=lambda f: f.stat().st_mtime) if d.is_dir() else []


def find(name, *dirs):
    for f in (Path(name), *(d / name for d in dirs if d)):
        if f.is_file():
            return f.resolve()
    raise StudioError(f"file non trovato: {name} (cercato anche in {', '.join(str(d) for d in dirs if d)})")


def imported():
    """Registrazioni già usate, per nome e dimensione."""
    return {(o["name"], o["size"]): f.parent.name for f in PROJECTS.glob("*/origine.json") for o in load_json(f)["files"]}


def online_only(f):
    """File di OneDrive e simili che sul disco non c'è: aprirlo lo farebbe scaricare."""
    return bool(getattr(f.stat(), "st_file_attributes", 0) & 0x401000)


def check_place():
    """Dove è stato estratto il programma: qui finiscono anche le copie delle clip."""
    parts = [p.lower() for p in ROOT.parts]
    if any(p.startswith("onedrive") for p in parts):
        print(f"AVVISO: il programma è dentro OneDrive ({ROOT}), che caricherebbe online le copie delle clip. Meglio spostarlo prima di continuare.")
    elif any(p in ("downloads", "download", "temp", "tmp") for p in parts):
        print(f"AVVISO: il programma è in una cartella di passaggio ({ROOT}), facile da svuotare per sbaglio. Meglio spostarlo prima di continuare.")
    free = shutil.disk_usage(ROOT).free / 1e9
    print(f"{'OK    ' if free >= 20 else 'AVVISO:'} disco del programma: {free:.0f} GB liberi")


def check():
    ok = True
    check_place()
    print(f"OK    Python {sys.version.split()[0]}")
    for name in ("ffmpeg", "ffprobe"):
        try:
            tool(name)
            print(f"OK    {name}")
        except StudioError as e:
            ok = False
            print(f"MANCA {name}: {e}")
    if ok:
        filters = subprocess.run([tool("ffmpeg"), "-hide_banner", "-filters"], capture_output=True, text=True).stdout
        if " ass " not in filters:
            ok = False
            print("MANCA il filtro dei sottotitoli: serve la versione completa di FFmpeg (winget install Gyan.FFmpeg)")
        gpu = ffmpeg(["-f", "lavfi", "-i", "color=s=640x360:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"], check=False).returncode == 0
        print("OK    scheda NVIDIA" if gpu else "NOTA  nessuna scheda NVIDIA utilizzabile: funziona, ma più lentamente")
        if gpu and not list(Path(sysconfig.get_paths()["purelib"]).glob("nvidia/cu*/bin")) and not shutil.which("cublas64_12.dll"):
            ok = False
            print("MANCANO le librerie della scheda NVIDIA, circa 2 GB: pip install -r Programma/requirements-nvidia.txt")
    for mod in ("faster_whisper", "cv2", "PIL", "jsonschema"):
        try:
            __import__(mod)
        except ImportError:
            ok = False
            print(f"MANCA {mod}: pip install -r Programma/requirements.txt")
    if CAPCUT.is_file():
        print("OK    CapCut")
    else:
        ok = False
        print("MANCA CapCut per PC, dove si rivedono i tagli: winget install ByteDance.CapCut, poi va aperto una volta")
    try:
        d = folder()
        print(f"OK    cartella di lavoro: {d} ({shutil.disk_usage(d).free / 1e9:.0f} GB liberi)")
        print(f"OK    clip: {'copiate da ' + str(clips()) if clips() else 'le mette l utente in ' + IN}")
    except StudioError as e:
        ok = False
        print(f"MANCA {e}")
    print("Tutto pronto." if ok else "Configurazione da completare.")
    return 0 if ok else 1


def setup(path, source=None):
    d = Path(path).expanduser()
    if not d.is_absolute():
        raise StudioError("indica il percorso completo, per esempio D:/Reel")
    d = d.resolve()
    if d == ROOT or ROOT in d.parents:
        raise StudioError("scegli una cartella fuori da quella del programma")
    src = Path(source).expanduser().resolve() if source else None
    if src and (not src.is_dir() or src == d or d in src.parents or src in d.parents):
        raise StudioError(f"la cartella delle clip {src} deve esistere ed essere separata da quella di lavoro")
    for sub in (IN, MUSIC, *([] if (d / "3 - Reel pronti").is_dir() else [DONE])):
        (d / sub).mkdir(parents=True, exist_ok=True)
    if not (d / "LEGGIMI.txt").exists():
        (d / "LEGGIMI.txt").write_text(LEGGIMI, encoding="utf-8-sig")
    old = load_json(CONFIG) if CONFIG.is_file() else {}
    save_json(CONFIG, old | {"folder": d.as_posix(), "clips": src.as_posix() if src else None})
    print(f"Cartella di lavoro pronta: {d}" + (f"\nLe clip si copiano da: {src}" if src else ""))
    if "onedrive" in str(d).lower():
        print("AVVISO: è dentro OneDrive, che caricherebbe online video molto pesanti. Meglio una cartella fuori.")
    free = shutil.disk_usage(d).free / 1e9
    if free < 20:
        print(f"AVVISO: restano solo {free:.0f} GB liberi, un video ne può usare alcuni.")


def answers(pairs):
    folder()
    cfg = load_json(CONFIG)
    for pair in pairs:
        key, sep, value = pair.partition("=")
        if not sep or not key.strip():
            raise StudioError(f'"{pair}": scrivi "nome=risposta"')
        cfg.setdefault("answers", {})[key.strip()] = value.strip()
    save_json(CONFIG, cfg)
    show_answers()


def show_answers():
    last = load_json(CONFIG).get("answers")
    print("Ultime risposte: " + ("; ".join(f"{k}: {v}" for k, v in last.items()) if last else "nessuna, è il primo video"))
    print("Stili: " + (", ".join(f.parent.name for f in sorted(STYLES.glob("*/REGOLE.md"))) or "nessuno, nella domanda 2 chiedi anche un video da imitare"))


def day(f):
    return datetime.datetime.fromtimestamp(f.stat().st_mtime).strftime("%d/%m/%Y %H:%M")


def show(source=None):
    d, used = folder(), imported()
    show_answers()
    started = sorted((o.parent for o in PROJECTS.glob("*/origine.json")), key=lambda w: -w.stat().st_mtime)
    print("Progetti: " + (", ".join(f"{w.name} ({'finito' if final_video(w.name).is_file() else 'da finire'})" for w in started) or "nessuno"))
    videos = files(d / IN, VIDEO_EXT)
    print(f'In "{IN}":' if videos else f'"{IN}" è vuota: {d / IN}')
    for f in videos:
        if online_only(f):
            print(f"  {f.name} | SOLO ONLINE: va scaricato prima")
            continue
        info, name = probe(f), used.get((f.name, f.stat().st_size))
        print(f"  {f.name} | {day(f)} | {info['duration']:.0f}s | {info['width']}x{info['height']} | {'già importato in ' + name if name else 'NUOVO'}")
    src = Path(source).expanduser() if source else clips()
    if src and not src.is_dir():
        raise StudioError(f"cartella non trovata: {src}")
    if src:
        found = sorted((f for f in src.rglob("*") if f.is_file() and f.suffix.lower() in VIDEO_EXT), key=lambda f: -f.stat().st_mtime)
        print(f"In {src}: {len(found)} clip" + (", le 60 più recenti:" if len(found) > 60 else ":"))
        for f in found[:60]:
            name = used.get((f.name, f.stat().st_size))
            print(f"  {f.relative_to(src).as_posix()} | {day(f)} | {f.stat().st_size / 1e6:.0f} MB | {'già importata in ' + name if name else 'NUOVA'}{' | SOLO ONLINE: va scaricata prima' if online_only(f) else ''}")
    songs = files(d / MUSIC, AUDIO_EXT)
    print("Musica: " + (", ".join(f.name for f in songs) or "nessuna"))


def new(name, videos, music):
    d = folder()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise StudioError("il nome può contenere solo lettere, numeri, - e _")
    w = PROJECTS / name
    if w.exists():
        raise StudioError(f"Progetti/{name} esiste già: scegli un altro nome")
    src = [find(v, d / IN, clips(), d) for v in videos]  # anche "1 - Da montare/nome.mp4", come lo scrive list
    song = find(music, d / MUSIC, d) if music else None
    if any(f.suffix.lower() not in VIDEO_EXT for f in src):
        raise StudioError("formato video non riconosciuto")
    if cloud := [f.name for f in src if online_only(f)]:
        raise StudioError(f"sono solo online, vanno prima scaricati sul PC: {', '.join(cloud)}")
    broken = []
    for f in src:
        try:
            if not probe(f)["has_video"]:
                broken.append(f.name)
        except StudioError:
            broken.append(f.name)
    if broken:
        raise StudioError(f"clip rovinate o ancora in registrazione: {', '.join(broken)}")
    size, free = sum(f.stat().st_size for f in src), shutil.disk_usage(PROJECTS).free
    if size * 3 > free:
        raise StudioError(f"le clip pesano {size / 1e9:.1f} GB e sul disco del programma restano {free / 1e9:.1f} GB: ne serve circa il triplo")
    w.mkdir(parents=True)
    for i, f in enumerate(src, 1):
        out = w / f"clip{i}{f.suffix.lower()}"
        shutil.copy2(f, out)
        print(f"{f.name} -> Progetti/{name}/{out.name}")
    if song:
        (w / "music").mkdir()
        shutil.copy2(song, w / "music" / f"brano{song.suffix.lower()}")
        print(f"{song.name} -> Progetti/{name}/music/brano{song.suffix.lower()}")
    save_json(w / "origine.json", {"files": [{"name": f.name, "size": f.stat().st_size, "path": f.as_posix(), "copy": f"clip{i}{f.suffix.lower()}"} for i, f in enumerate(src, 1)], "music": song.name if song else None})


def deliver(name):
    base, video = done_dir(), final_video(name)
    if not video.is_file():
        raise StudioError(f"nessun video finito in Progetti/{name}/finale: lancia monta.py {name} --finale")
    if (PROJECTS / name / "edit_plan.json").stat().st_mtime > video.stat().st_mtime:
        raise StudioError(f"il piano è cambiato dopo il video finito: lancia monta.py {name} --finale e poi consegna")
    out, n = base / name, 2
    while out.exists():  # la consegna precedente può essere aperta in CapCut: non si tocca
        out, n = base / f"{name} v{n}", n + 1
    out.mkdir(parents=True)
    shutil.copy2(video, out / f"{out.name}.mp4")
    r = subprocess.run([sys.executable, str(PROGRAM / "timeline.py"), name, "--to", str(out / "Progetto modificabile")])
    if r.returncode:  # titoli, frasi al centro o clean già fatto: almeno i pezzi separati
        import render
        shutil.rmtree(out / "Progetto modificabile", ignore_errors=True)
        render.export_segments(load_plan(name), name)
        shutil.copytree(work_dir(name) / "capcut_kit", out / "Pezzi separati")
        (out / "Pezzi separati" / "COME SI USA.txt").write_text(PIECES_HELP, encoding="utf-8-sig")
        print("NOTA: niente progetto già pronto (motivo qui sopra), ma in \"Pezzi separati\" ci sono i file per rimontarlo a mano")
    else:
        (out / "Progetto modificabile" / "COME SI APRE.txt").write_text(PROJECT_HELP, encoding="utf-8-sig")
    print(f"Consegnato in {out}")


def copies(name):
    """Coppie (copia nel progetto, originale) e copie il cui originale non c'è più o è cambiato."""
    w = PROJECTS / name
    rows = load_json(w / "origine.json")["files"]
    if any("copy" not in o for o in rows):
        raise StudioError(f"{name} è stato importato con una versione precedente: non so quali sono gli originali")
    pairs = [(w / o["copy"], Path(o["path"])) for o in rows]
    lost = [src.name for (_, src), o in zip(pairs, rows) if not src.is_file() or src.stat().st_size != o["size"]]
    return pairs, lost


def clean(name):
    pairs, lost = copies(name)
    if not any(re.fullmatch(re.escape(name) + r"( v\d+)?", f.stem) for f in done_dir().glob("*/*.mp4")):
        raise StudioError(f"{name} non è ancora stato consegnato: prima reel.py deliver")
    if lost:
        raise StudioError(f"non cancello niente: gli originali di {', '.join(lost)} non ci sono più, queste copie sono le uniche")
    work = work_dir(name)
    gone = [*(c for c, _ in pairs if c.is_file()), *((f for f in work.rglob("*") if f.is_file()) if work.is_dir() else ())]
    size = sum(f.stat().st_size for f in gone)
    for c, _ in pairs:
        c.unlink(missing_ok=True)
    if work.is_dir():
        shutil.rmtree(work)
    print(f"Liberati {size / 1e9:.1f} GB. Restano gli originali, il montaggio e il video finito. Per correggerlo ancora: reel.py restore {name}")


def restore(name):
    pairs, lost = copies(name)
    if lost:
        raise StudioError(f"originali non trovati: {', '.join(lost)}")
    for copy, src in pairs:
        if not copy.is_file():
            shutil.copy2(src, copy)
            print(f"{src.name} -> Progetti/{name}/{copy.name}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    q = sub.add_parser("setup")
    q.add_argument("--folder", required=True)
    q.add_argument("--clips", help="cartella da cui copiare le clip; senza, le mette l'utente a mano")
    sub.add_parser("list").add_argument("--from", dest="source", help="un'altra cartella di clip, solo per questa volta")
    sub.add_parser("answers").add_argument("--set", nargs="+", required=True, metavar="NOME=RISPOSTA")
    q = sub.add_parser("new")
    q.add_argument("name")
    q.add_argument("--video", nargs="+", required=True)
    q.add_argument("--music")
    for cmd in ("deliver", "clean", "restore"):
        sub.add_parser(cmd).add_argument("name")
    a = ap.parse_args()
    if a.cmd == "check":
        return check()
    if a.cmd == "setup":
        return setup(a.folder, a.clips)
    if a.cmd == "list":
        return show(a.source)
    if a.cmd == "answers":
        return answers(a.set)
    if a.cmd == "new":
        return new(a.name, a.video, a.music)
    return {"deliver": deliver, "clean": clean, "restore": restore}[a.cmd](a.name)


if __name__ == "__main__":
    cli(main)
