"""Prima bozza di edit_plan.json: tiene il parlato, toglie le pause, separa intro e gameplay.

  python Programma/draft.py NOME --preset "STILE" --profile pc1 --intro-end 9.5
"""
import argparse

from common import StudioError, cli, load_json, load_preset, load_profile, project_dir, rel, save_json


def speech_blocks(words, duration, cfg):
    blocks = []
    for w in words:
        if blocks and w["start"] - blocks[-1][1] <= cfg["max_gap_s"]:
            blocks[-1][1] = max(blocks[-1][1], w["end"])
        else:
            blocks.append([w["start"], w["end"]])
    padded = []
    for s, e in blocks:
        s, e = max(0.0, s - cfg["pad_before_s"]), min(duration, e + cfg["pad_after_s"])
        if e - s >= cfg["min_segment_s"]:
            padded.append((max(s, padded[-1][1]) if padded else s, e))
    return padded


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--preset", required=True, help="nome della cartella in Stili Video")
    ap.add_argument("--profile")
    ap.add_argument("--intro-end", type=float, default=0.0, help="secondo in cui finisce la facecam centrata")
    ap.add_argument("--force", action="store_true", help="sovrascrive un piano esistente")
    a = ap.parse_args()

    pdir = project_dir(a.project)
    target = pdir / "edit_plan.json"
    if target.exists() and not a.force:
        raise StudioError(f"{rel(target)} esiste già: modificalo, oppure usa --force per rifarlo da zero")
    cfg = load_preset(a.preset)["draft"]
    if a.profile:
        load_profile(a.preset, a.profile)
    transcript = load_json(pdir / "analysis" / "transcript.json")["sources"]
    metrics = load_json(pdir / "analysis" / "metrics.json")["sources"]

    segments = []
    for k, (sid, t) in enumerate(transcript.items()):
        cut = a.intro_end if k == 0 else 0.0
        for s, e in speech_blocks(t["words"], metrics[sid]["duration"], cfg):
            pieces = [(s, cut), (cut, e)] if s < cut < e else [(s, e)]
            for ps, pe in pieces:
                if pe - ps < 0.1:
                    continue
                segments.append({"id": f"s{len(segments) + 1:02d}", "source": sid, "start": round(ps, 3), "end": round(pe, 3),
                                 "layout": cfg["intro_layout"] if pe <= cut else cfg["main_layout"],
                                 "note": " ".join(w["word"] for w in t["words"] if ps <= (w["start"] + w["end"]) / 2 < pe)[:90]})
    if not segments:
        raise StudioError("nessun parlato trovato: scrivi edit_plan.json a mano")
    plan = {"version": 1, "project": a.project, "preset": a.preset}
    if a.profile:
        plan["profile"] = a.profile
    plan.update(sources=[{"id": s, "file": t["file"]} for s, t in transcript.items()], segments=segments,
                subtitles={"keywords": [], "replacements": {}, "word_edits": {}}, sfx=[], overlays=[])
    save_json(target, plan)
    total = sum(m["duration"] for m in metrics.values())
    print(f"{rel(target)}: {len(segments)} segmenti, {sum(s['end'] - s['start'] for s in segments):.1f}s su {total:.1f}s")


if __name__ == "__main__":
    cli(main)
