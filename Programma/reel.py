"""Cartella di lavoro dell'utente: dove mette le registrazioni e dove trova i video finiti.

  python Programma/reel.py check                                  controlla programmi e cartella
  python Programma/reel.py setup --folder "D:/Video" [--clips "D:/Clip"]   cartella di lavoro e, se c'è, quella da cui copiare le clip
  python Programma/reel.py list                                   registrazioni in attesa e reel già importati
  python Programma/reel.py new NOME --video FILE [FILE...] [--music FILE]   prepara Progetti/NOME
  python Programma/reel.py deliver NOME                           copia video finito e progetto modificabile in "3 - Video pronti"

FILE può essere il solo nome, se sta nella cartella giusta. Gli originali non vengono mai modificati né spostati.
"""
import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

from common import PROGRAM, PROJECTS, ROOT, VIDEO_EXT, StudioError, cli, ffmpeg, final_video, load_json, probe, save_json, tool

CONFIG = ROOT / "config.json"
IN, MUSIC, DONE = "1 - Da montare", "2 - Musica", "3 - Video pronti"
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".webm"}
LEGGIMI = f"""COME FUNZIONA

1. Metti i video in "{IN}". Se hai indicato una cartella da cui copiare le clip, non serve.
2. Se vuoi una canzone, mettila in "{MUSIC}".
3. Apri l'assistente nella cartella del programma e scrivi:
   monta il video nuovo
4. Trovi tutto in "{DONE}": il video finito e la cartella per ritoccarlo in CapCut.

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


def check():
    ok = True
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
    for mod in ("faster_whisper", "cv2", "PIL", "jsonschema"):
        try:
            __import__(mod)
        except ImportError:
            ok = False
            print(f"MANCA {mod}: pip install -r Programma/requirements.txt")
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
    save_json(CONFIG, {"folder": d.as_posix(), "clips": src.as_posix() if src else None})
    print(f"Cartella di lavoro pronta: {d}" + (f"\nLe clip si copiano da: {src}" if src else ""))
    if "onedrive" in str(d).lower():
        print("AVVISO: è dentro OneDrive, che caricherebbe online video molto pesanti. Meglio una cartella fuori.")
    free = shutil.disk_usage(d).free / 1e9
    if free < 20:
        print(f"AVVISO: restano solo {free:.0f} GB liberi, un video ne può usare alcuni.")


def show():
    d, used = folder(), imported()
    videos = files(d / IN, VIDEO_EXT)
    print(f'In "{IN}":' if videos else f'"{IN}" è vuota: {d / IN}')
    for f in videos:
        info, name = probe(f), used.get((f.name, f.stat().st_size))
        print(f"  {f.name} | {info['duration']:.0f}s | {info['width']}x{info['height']} | {'già importato in ' + name if name else 'NUOVO'}")
    src = clips()
    if src:
        found = sorted((f for f in src.rglob("*") if f.is_file() and f.suffix.lower() in VIDEO_EXT), key=lambda f: -f.stat().st_mtime)
        print(f"In {src}: {len(found)} clip" + (", le 60 più recenti:" if len(found) > 60 else ":"))
        for f in found[:60]:
            name = used.get((f.name, f.stat().st_size))
            print(f"  {f.relative_to(src).as_posix()} | {f.stat().st_size / 1e6:.0f} MB | {'già importata in ' + name if name else 'NUOVA'}")
    songs = files(d / MUSIC, AUDIO_EXT)
    print("Musica: " + (", ".join(f.name for f in songs) or "nessuna"))


def new(name, videos, music):
    d = folder()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise StudioError("il nome può contenere solo lettere, numeri, - e _")
    w = PROJECTS / name
    if w.exists():
        raise StudioError(f"Progetti/{name} esiste già: scegli un altro nome")
    src = [find(v, d / IN, clips()) for v in videos]
    song = find(music, d / MUSIC) if music else None
    if any(f.suffix.lower() not in VIDEO_EXT for f in src):
        raise StudioError("formato video non riconosciuto")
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
    save_json(w / "origine.json", {"files": [{"name": f.name, "size": f.stat().st_size} for f in src], "music": song.name if song else None})


def deliver(name):
    base, video = done_dir(), final_video(name)
    if not video.is_file():
        raise StudioError(f"nessun video finito in Progetti/{name}/finale: servono render.py e, se il piano ha effetti, effects.py")
    out, n = base / name, 2
    while out.exists():  # la consegna precedente può essere aperta in CapCut: non si tocca
        out, n = base / f"{name} v{n}", n + 1
    out.mkdir(parents=True)
    shutil.copy2(video, out / f"{out.name}.mp4")
    r = subprocess.run([sys.executable, str(PROGRAM / "timeline.py"), name, "--to", str(out / "Progetto modificabile")])
    if r.returncode:
        print("NOTA: video consegnato, ma senza progetto modificabile (motivo qui sopra). Per CapCut c'è render.py --segments")
    print(f"Consegnato in {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    q = sub.add_parser("setup")
    q.add_argument("--folder", required=True)
    q.add_argument("--clips", help="cartella da cui copiare le clip; senza, le mette l'utente a mano")
    sub.add_parser("list")
    q = sub.add_parser("new")
    q.add_argument("name")
    q.add_argument("--video", nargs="+", required=True)
    q.add_argument("--music")
    sub.add_parser("deliver").add_argument("name")
    a = ap.parse_args()
    if a.cmd == "check":
        return check()
    if a.cmd == "setup":
        return setup(a.folder, a.clips)
    if a.cmd == "list":
        return show()
    if a.cmd == "new":
        return new(a.name, a.video, a.music)
    return deliver(a.name)


if __name__ == "__main__":
    cli(main)
