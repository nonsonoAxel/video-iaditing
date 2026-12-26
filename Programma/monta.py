"""Dal piano al video con un comando solo.

  python Programma/monta.py NOME             bozza piccola e veloce, con i controlli e le immagini da guardare
  python Programma/monta.py NOME --finale    il video vero, a piena risoluzione: una volta sola, a bozza approvata

Si ferma prima del render se `verify.py --cuts` trova un ERRORE; con --forza va avanti lo stesso.
"""
import argparse
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("project")
ap.add_argument("--finale", action="store_true")
ap.add_argument("--forza", action="store_true")
args = ap.parse_args()
if args.finale:
    os.environ.pop("MONTA_BOZZA", None)
else:
    os.environ["MONTA_BOZZA"] = "1"  # prima di importare common, che la legge; la ereditano anche gli script lanciati qui

from common import PROGRAM, StudioError, cli, expand_effects, final_video, load_plan, rel, resolve_anchor, work_dir  # noqa: E402


def run(script, *more, may_fail=False):
    r = subprocess.run([sys.executable, "-X", "utf8", str(PROGRAM / script), *more], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode and not may_fail:
        raise StudioError(f"{script} si è fermato:\n{(r.stdout + r.stderr).strip()[-3000:]}")
    return r.returncode, r.stdout.strip()


def effect_times(p, soon_s=.4, written_s=1.0, apart_s=.7):
    """Un istante per effetto, quando è ben visibile: le scritte devono finire di comporsi. Quelli quasi insieme contano una volta."""
    cfg, out = p["design"].get("effects") or {}, []
    for t in sorted(resolve_anchor(e["anchor"], p["timeline"], e["type"]) + shift + (written_s if e["type"] == "text" else soon_s)
                    for _, e, shift in expand_effects(p["plan"].get("effects"), cfg, p["timeline"])):
        if out and t - out[-1] < apart_s:
            out.pop()
        out.append(min(t, p["duration"] - .1))
    return out


def main():
    began, name = time.time(), args.project
    p = load_plan(name)
    wrong, text = run("verify.py", name, "--cuts", may_fail=True)
    if wrong and not args.forza:
        print(text)
        raise StudioError("sistema gli ERRORI nel piano e rilancia; il render non è partito")
    run("render.py", name)
    if p["plan"].get("effects"):
        run("effects.py", name)
    video = final_video(name)
    jobs = [("verify.py", name)]
    if not args.finale:
        times = effect_times(p)
        jobs += [("look.py", "--cuts", name), ("look.py", rel(video), *(["--times", ",".join(f"{t:.2f}" for t in times)] if times else []))]
    with ThreadPoolExecutor(3) as pool:
        (failed, report), *looks = pool.map(lambda j: run(*j, may_fail=j[0] == "verify.py"), jobs)
    print(report)
    if not args.finale:
        blocks = [b.splitlines() for b in (work_dir(name) / "capcut_kit" / "subs.srt").read_text(encoding="utf-8").strip().split("\n\n")]
        blocks = [f"{int(b[1][3:5]) * 60 + int(b[1][6:8])}.{b[1][9]} {' '.join(b[2:])}" for b in blocks if len(b) > 2]
        if blocks:
            print("Sottotitoli (secondo nel video e testo), da rileggere uno per uno:\n  " + "\n  ".join(blocks))
        files = [", ".join(out.splitlines()) for _, out in looks]
        print(f"Immagini da aprire: prima e dopo ogni taglio {files[0]}; {'effetti' if times else 'panoramica'} {files[1]}")
    print(f"{'VIDEO FINALE' if args.finale else 'BOZZA'} {rel(video)}, {p['duration']:.1f}s, fatta in {time.time() - began:.0f}s"
          + ("" if args.finale else f". Quando va bene: monta.py {name} --finale"))
    if args.finale:
        lost, page = run("revisione.py", name, "--video", str(video), may_fail=True)
        if not lost:
            print(f"Pagina per rivederlo e segnare le correzioni: {page.splitlines()[-2]}")
    return failed


if __name__ == "__main__":
    cli(main)
