"""Calibrazione dei crop: griglia con coordinate, scrittura del profilo, anteprima del layout.

  python Programma/calibrate_crop.py Progetti/NOME/clip.mp4 --time 30 --profile pc1
  python Programma/calibrate_crop.py Progetti/NOME/clip.mp4 --time 30 --profile pc1 --set facecam=0,760,480,320
  python Programma/calibrate_crop.py Progetti/NOME/clip.mp4 --time 30 --profile pc1 --layout split
Serve sempre anche --preset "STILE". I nomi delle regioni sono liberi; "facecam" è quello che effects.py riconosce come webcam.
Aggiungi --confirm quando i crop sono stati controllati a occhio.
"""
import argparse
import re
from pathlib import Path

from common import FONTS, StudioError, cli, ffmpeg, layout_filter, load_json, load_preset, owner_dir, probe, region_rect, rel, save_json, style_dir

COLORS = ("lime", "cyan", "yellow", "orange", "magenta", "white")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--time", type=float, default=10.0)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--preset", required=True, help="nome della cartella in Stili Video")
    ap.add_argument("--set", action="append", default=[], metavar="REGIONE=x,y,w,h")
    ap.add_argument("--layout", help="anteprima del risultato con questo layout")
    ap.add_argument("--confirm", action="store_true", help="segna il profilo come calibrato")
    a = ap.parse_args()

    video, pfile = Path(a.video).resolve(), style_dir(a.preset) / "inquadrature" / f"{a.profile}.json"
    info = probe(video)
    if pfile.exists():
        profile = load_json(pfile)
    else:
        others = sorted(pfile.parent.glob("*.json"))  # si parte da un'inquadratura esistente dello stesso stile
        base = load_json(others[0]) if others else {"reference": [info["width"], info["height"]], "regions": {}}
        profile = {**base, "name": a.profile, "calibrated": False}

    if a.set:
        size = [info["width"], info["height"]]
        if profile["reference"] != size:  # i rettangoli esistenti seguono la nuova risoluzione
            profile["regions"] = {k: list(region_rect(k, profile, info)) for k in profile["regions"]}
            profile["reference"] = size
        for item in a.set:
            key, _, val = item.partition("=")
            try:
                rect = [int(v) for v in val.split(",")]
            except ValueError:
                rect = []
            if not re.fullmatch(r"[a-z][a-z0-9_]*", key) or len(rect) != 4:
                raise StudioError(f"--set non valido: {item} (nome minuscolo=x,y,w,h)")
            profile["regions"][key] = rect
            region_rect(key, profile, info)
        profile["calibrated"] = False
    if a.confirm:
        profile["calibrated"] = True
    if a.set or a.confirm:
        save_json(pfile, profile)
        print(f"Salvato {rel(pfile)}")

    folder = owner_dir(video) / "calibration"
    folder.mkdir(parents=True, exist_ok=True)
    seek = ["-ss", a.time, "-i", video, "-frames:v", "1"]
    if a.layout:
        preset = load_preset(a.preset)
        if a.layout not in preset["layouts"]:
            raise StudioError(f"layout: {', '.join(preset['layouts'])}")
        out = folder / f"layout_{a.layout}.png"
        ffmpeg([*seek, "-filter_complex", layout_filter("0:v:0", "v", preset["layouts"][a.layout], profile, info,
                                                        preset["output"], "p"), "-map", "[v]", out])
    else:
        out, step = folder / "grid.png", 120
        text = f"drawtext=fontfile=Montserrat-ExtraBold.ttf:fontsize={max(14, info['height'] // 54)}:borderw=3:bordercolor=black"
        f = [f"drawgrid=w={step}:h={step}:t=1:c=white@0.45"]
        f += [f"{text}:fontcolor=white:text={x}:x={x + 4}:y=4" for x in range(0, info["width"], step)]
        f += [f"{text}:fontcolor=white:text={y}:x=4:y={y + 4}" for y in range(step, info["height"], step)]
        for i, k in enumerate(profile["regions"]):
            x, y, w, h = region_rect(k, profile, info)
            c = COLORS[i % len(COLORS)]
            f += [f"drawbox={x}:{y}:{w}:{h}:{c}:4", f"{text}:fontcolor={c}:text={k}:x={x + 10}:y={y + h // 2}"]
        ffmpeg([*seek, "-vf", ",".join(f), out], cwd=FONTS)
    print(rel(out))


if __name__ == "__main__":
    cli(main)
