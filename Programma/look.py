"""Griglie di fotogrammi con timestamp, per "guardare" un video con strumenti che leggono solo immagini.

  python Programma/look.py Progetti/NOME/clip.mp4                panoramica di tutto il video
  python Programma/look.py Progetti/NOME/clip.mp4 --from 10 --to 20 --every 0.5
  python Programma/look.py Progetti/NOME/clip.mp4 --times 12.4,12.5,12.6
  python Programma/look.py --cuts NOME                       prima/dopo ogni taglio del montaggio
  python Programma/look.py --cuts NOME VIDEO                 lo stesso per un video fatto da una griglia di clip: "dopo" è a metà dissolvenza
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import FONTS, StudioError, base_video, cli, ffmpeg, final_video, load_json, load_plan, owner_dir, probe, project_dir, rel, temp_dir

FONT = "Montserrat-ExtraBold.ttf"


def starts(name, pdir, video, fps):
    """Il secondo in cui comincia ogni pezzo del video. Se nasce da una griglia di clip in secondi si legge quella, altrimenti il piano."""
    grids = [pdir / f"{video.stem}.json", *([pdir / "griglia.json"] if video.stem == name else [])]
    for f in grids:
        g = load_json(f) if f.is_file() else {}
        if "cartella" in g:
            out, n = [], 0
            for c in g["clip"]:
                out.append(n / fps)
                n += round((c["a"] - c["da"]) * fps)
            return out
    if not (pdir / "edit_plan.json").is_file():
        raise StudioError(f"non so quali clip ci sono in {video.name}: manca {rel(grids[0])} o edit_plan.json")
    return [s["t0"] for s in load_plan(name)["timeline"]]


def sheet(video, times, folder, name, per_sheet=24):
    """Estrae i fotogrammi richiesti e li impagina. Restituisce i PNG creati."""
    video, folder = Path(video).resolve(), Path(folder)
    info = probe(video)
    vertical = info["height"] > info["width"]
    cols, width = (8, 240) if vertical else (4, 480)
    folder.mkdir(parents=True, exist_ok=True)
    last = max(0.0, info["duration"] - 0.05)
    times = [min(max(0.0, t), last) for t in times]
    made = []
    with temp_dir() as tmp:
        def grab(job):
            i, t = job
            label = (f"drawtext=fontfile={FONT}:text='{t:.2f}s':x=8:y=8:fontsize=26:fontcolor=white:"
                     "box=1:boxcolor=black@0.7:boxborderw=6")
            # cwd nella cartella font: niente percorsi Windows da proteggere dentro il filtro
            ffmpeg(["-ss", f"{t:.3f}", "-i", video, "-frames:v", "1", "-vf", f"scale={width}:-2,{label}",
                    Path(tmp) / f"{i:04d}.png"], cwd=FONTS)
        step = (times[-1] - times[0]) / (len(times) - 1) if len(times) > 1 else 0
        even = 0 < step <= 1.5 and all(abs(t - times[0] - i * step) < 0.01 for i, t in enumerate(times))
        if even:  # una sola decodifica: molto più veloce con AV1 e keyframe radi
            label = (f"drawtext=fontfile={FONT}:text='%{{eif\\:floor(t+{times[0]:.3f}+0.005)\\:d}}.%{{eif\\:"
                     f"mod(floor((t+{times[0]:.3f}+0.005)*100)\\,100)\\:d\\:2}}s':x=8:y=8:fontsize=26:fontcolor=white:"
                     "box=1:boxcolor=black@0.7:boxborderw=6")
            ffmpeg(["-ss", f"{times[0]:.3f}", "-t", f"{step * len(times) + 0.5:.3f}", "-i", video,
                    "-vf", f"select='gte(t,selected_n*{step:.6f}-0.002)',scale={width}:-2,{label}", "-fps_mode", "passthrough", "-frames:v", len(times),
                    "-start_number", "0", Path(tmp) / "%04d.png"], cwd=FONTS)
        else:
            with ThreadPoolExecutor(6) as pool:
                list(pool.map(grab, enumerate(times)))
        for k in range(0, len(times), per_sheet):
            n = min(per_sheet, len(times) - k)
            c = min(cols, n)
            out = folder / f"{name}_{k // per_sheet + 1:02d}.png"
            ffmpeg(["-start_number", k, "-i", Path(tmp) / "%04d.png", "-frames:v", "1",
                    "-vf", f"trim=end_frame={n},tile={c}x{-(-n // c)}:padding=6:color=0x202020", out])
            made.append(out)
    return made


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", nargs="?")
    ap.add_argument("--cuts", metavar="NOME")
    ap.add_argument("--from", dest="t0", type=float, default=0.0)
    ap.add_argument("--to", dest="t1", type=float)
    ap.add_argument("--every", type=float)
    ap.add_argument("--times")
    a = ap.parse_args()

    if a.cuts and a.video:
        video = Path(a.video).resolve()
        if not video.is_file():
            raise StudioError(f"video mancante: {a.video}")
        fps = probe(video)["fps_avg"]
        times = [t for s in starts(a.cuts, project_dir(a.cuts), video, fps)[1:] for t in (s - 1.5 / fps, s + 4.5 / fps)] or [0.0]
        name, folder = f"cuts_{video.stem}", project_dir(a.cuts) / "look"
    elif a.cuts:
        p = load_plan(a.cuts)
        video = base_video(a.cuts, p["plan"])
        if not video.is_file():  # effetti scritti dopo il primo render: la base pulita non è stata ancora rifatta
            video = final_video(a.cuts)
        eps = 1.5 / p["preset"]["output"]["fps"]
        times = [t for s in p["timeline"][1:] for t in (s["t0"] - eps, s["t0"] + eps)] or [0.0]
        name, folder = "cuts", project_dir(a.cuts) / "look"
    elif a.video:
        video = Path(a.video).resolve()
        if not video.is_file():
            raise StudioError(f"video mancante: {a.video}")
        end = min(a.t1 or 1e9, probe(video)["duration"])
        if a.times:
            times = [float(t) for t in a.times.split(",")]
        else:
            step = a.every or max(0.25, (end - a.t0) / 24)
            times = [a.t0 + step * (i + 0.5) for i in range(int((end - a.t0) / step))] or [a.t0]
        if len(times) > 192:
            raise StudioError(f"{len(times)} fotogrammi sono troppi: aumenta --every o restringi --from/--to")
        folder = owner_dir(video) / "look"
        name = video.stem  # le viste parziali hanno un nome proprio: non sovrascrivono la panoramica
        if a.times or a.t0 or a.t1:
            name += f"_{times[0]:.1f}-{times[-1]:.1f}s"
    else:
        raise StudioError("indica un video oppure --cuts NOME")
    for p in sheet(video, times, folder, name):
        print(rel(p))


if __name__ == "__main__":
    cli(main)
