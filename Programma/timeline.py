"""Stadio 5: progetto modificabile a mano, con una timeline XML (Final Cut Pro 7) per CapCut 10, Premiere e DaVinci.

  python Programma/timeline.py NOME [--to CARTELLA]      predefinita: Progetti/NOME/finale/progetto

Tracce: V1 montaggio pulito con la voce (un secondo di margine per lato), V2 un pezzo per ogni momento con effetti,
V3 sottotitoli come immagini trasparenti; audio: voce, musica, suoni degli effetti. Togliendo un pezzo da V2 resta sotto
il video pulito. Prima servono render.py e, con gli effetti, effects.py. La cartella non va spostata: l'XML contiene i percorsi.
"""
import argparse
import shutil
import subprocess
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.sax.saxutils import escape

import render
import subs
from common import FONTS, StudioError, cli, encoder_args, ffmpeg, load_json, load_plan, out_dir, project_dir, tool, work_dir

MARGIN = 1.0


def clips_base(p, folder):
    """V1: i segmenti con margine, volume già regolato."""
    fps, gains = p["preset"]["output"]["fps"], render.gains(p, render.cut_all(p))
    limit = 10 ** (-5 / 20)  # spazio per musica e suoni, che qui si sommano senza limiter

    def one(job):
        i, (s, g) = job
        src, speed = p["sources"][s["source"]], s["speed"]
        pre = int(min(MARGIN, s["start"] / speed) * fps)
        post = int(max(0, min(MARGIN, (src["duration"] - s["start"] - s["src_len"]) / speed)) * fps)
        n = pre + s["frames"] + post
        w = {**s, "start": s["start"] - pre / fps * speed, "frames": n, "duration": n / fps, "src_len": n / fps * speed}
        seek, args = render.seg_input(w, src)
        graph = (render.seg_video(w, p, 0, seek, "v", "g") + ";" + render.seg_audio(w, src, 0, seek, "a0", p["preset"]["layouts"][s["layout"]])
                 + f";[a0]volume={g:.2f}dB,alimiter=limit={limit:.4f}:level=false:latency=true,aresample=48000[a]")
        f = folder / f"V1_{i:02d}_{s['id']}.mp4"
        ffmpeg([*args, "-filter_complex", graph, "-map", "[v]", "-map", "[a]", *encoder_args(), "-c:a", "aac", "-b:a", "256k", f])
        t0 = round(s["t0"] * fps)
        return dict(file=f, start=t0, end=t0 + s["frames"], inn=pre, length=n, video=True, audio=True)

    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(one, enumerate(zip(p["timeline"], gains), 1)))


def moments(items, dur):
    """Unisce gli effetti che si toccano: ogni gruppo diventa un pezzo della traccia V2."""
    out = []
    for a, b in sorted(items):
        if out and a <= out[-1][1] + .12:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(max(0.0, a), min(dur, b)) for a, b in out]


def clips_effects(name, folder):
    import cv2

    import effects
    cv2.setNumThreads(1)
    fx = effects.Fx(name)
    groups = moments(fx.spans, fx.dur)
    base = fx.cfg.get("cam_drift", 0)

    def drift(t):  # il leggero movimento della webcam si annulla ai bordi: nessuno scatto rispetto alla V1
        g = next(((a, b) for a, b in groups if a - .02 <= t <= b + .02), None)
        if not g:
            return 0
        rise = 1 if g[0] <= .02 else effects.ease((t - g[0]) / .25)
        fall = 1 if g[1] >= fx.dur - .02 else effects.ease((g[1] - t) / .25)
        return base * min(rise, fall)
    fx.drift = drift
    video, audio = [], []

    def one(job):
        i, (a, b) = job
        i0, i1 = round(a * fx.fps), min(fx.n, round(b * fx.fps))
        f = folder / f"V2_{i:02d}_effetti.mp4"
        src = fx.reader(i0 / fx.fps, i1 - i0)
        dst = subprocess.Popen([tool("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{fx.W}x{fx.H}", "-r", str(fx.fps), "-i", "-",
                                "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", *encoder_args(), "-colorspace", "bt709",
                                "-color_primaries", "bt709", "-color_trc", "bt709", str(f)], stdin=subprocess.PIPE)
        for k in range(i0, i1):
            frame = fx.read(src)
            if frame is None:
                break
            dst.stdin.write(fx.frame(frame, k).data)
        else:
            k += 1
        dst.stdin.close()
        src.stdout.close()
        if dst.wait() or k != i1:
            raise StudioError(f"{f.name} incompleto: rilancia render.py")
        return dict(file=f, start=i0, end=i1, inn=0, length=i1 - i0, video=True, audio=False)

    with ThreadPoolExecutor(4) as pool:
        video = list(pool.map(one, enumerate(groups, 1)))
    everything = fx.sounds
    for i, (a, _) in enumerate(groups, 1):
        nxt = groups[i][0] if i < len(groups) else 1e9
        mine = [s for s in everything if (i == 1 or s[1] >= a - .3) and s[1] < nxt - .3]
        if not mine:
            continue
        t0 = min(s[1] for s in mine)
        i0 = int(t0 * fx.fps)
        end = 0.0
        for path, t, _ in mine:
            with wave.open(str(path)) as h:
                end = max(end, t + h.getnframes() / h.getframerate())
        i1 = min(fx.n, int(end * fx.fps) + 2)
        f = folder / f"A3_{i:02d}_suoni.wav"
        fx.sounds, fx.dur = [(q, t - i0 / fx.fps, g) for q, t, g in mine], (i1 - i0) / fx.fps
        fx.mix_sounds(f)
        audio.append(dict(file=f, start=i0, end=i1, inn=0, length=i1 - i0, video=False, audio=True, channels=1))
    lanes = [[], []]  # le code dei suoni possono accavallarsi: due tracce
    for c in audio:
        lane = next((x for x in lanes if not x or x[-1]["end"] <= c["start"]), None)
        if lane is None:
            lane = lanes[0]
            c = {**c, "start": lane[-1]["end"], "inn": lane[-1]["end"] - c["start"]}
        lane.append(c)
    return video, [x for x in lanes if x]


def clips_captions(name, p, folder):
    """V3: un'immagine trasparente per ogni sottotitolo, identica a quella del video finito."""
    out, fps = p["preset"]["output"], p["preset"]["output"]["fps"]
    words = subs.timeline_words(p, load_json(project_dir(name) / "analysis" / "transcript.json")["sources"])
    spans, jobs, last = subs.group(words, p["preset"]["subtitles"]), [], 0
    for i, (g, a, b) in enumerate(spans, 1):
        i0, i1 = max(last, round(a * fps)), min(round(p["duration"] * fps), round(b * fps))
        if i1 - i0 < 2:
            continue
        last = i1
        jobs.append((i, [(g, 0.0, 10.0)], i0, i1))

    def one(job):
        i, span, i0, i1 = job
        g = [{**w, "start": 0.0, "end": 9.0} for w in span[0][0]]
        plan = {**p, "timeline": [{**s, "title": None, "cards": None} for s in p["timeline"]]}
        ass = folder / f"s{i:02d}.ass"
        lines = subs.ass([(g, 0.0, 10.0)], plan)
        ass.write_text(lines, encoding="utf-8")
        f = folder / f"V3_{i:02d}_testo.png"
        ffmpeg(["-f", "lavfi", "-i", f"color=c=black@0:s={out['width']}x{out['height']}:d=1,format=rgba", "-frames:v", "1",
                "-vf", f"ass={ass.name}:fontsdir=fonts:alpha=1", f], cwd=folder)
        ass.unlink()
        return dict(file=f, start=i0, end=i1, inn=0, length=i1 - i0, video=True, audio=False, still=True)

    shutil.copytree(FONTS, folder / "fonts", dirs_exist_ok=True)
    try:
        with ThreadPoolExecutor(6) as pool:
            return list(pool.map(one, jobs))
    finally:
        shutil.rmtree(folder / "fonts")


def xmeml(title, p, videos, audios):
    out = p["preset"]["output"]
    fps, total = out["fps"], round(p["duration"] * out["fps"])
    rate, seen, serial = f"<rate><timebase>{fps}</timebase><ntsc>FALSE</ntsc></rate>", {}, [0]

    def file_tag(c):
        key = c["file"]
        if key in seen:
            return f'<file id="{seen[key]}"/>'
        seen[key] = f"file-{len(seen) + 1}"
        media, (wide, high) = "", c.get("size", (out["width"], out["height"]))
        if c["video"]:
            media += f"<video><duration>{c['length']}</duration><samplecharacteristics>{rate}<width>{wide}</width><height>{high}</height><pixelaspectratio>square</pixelaspectratio><anamorphic>FALSE</anamorphic></samplecharacteristics></video>"
        if c["audio"]:
            media += f"<audio><samplecharacteristics><depth>16</depth><samplerate>48000</samplerate></samplecharacteristics><channelcount>{c.get('channels', 2)}</channelcount></audio>"
        url = "file://localhost/" + key.as_posix().replace("%", "%25").replace(" ", "%20").replace("#", "%23").replace(":", "%3a", 1)
        return (f'<file id="{seen[key]}"><name>{escape(key.name)}</name><pathurl>{escape(url)}</pathurl>{rate}<duration>{c["length"]}</duration>'
                f"<timecode>{rate}<string>00:00:00:00</string><frame>0</frame><displayformat>NDF</displayformat></timecode><media>{media}</media></file>")

    def clip(c, kind, links=""):
        serial[0] += 1
        c.setdefault("ids", {})[kind] = f"clip-{serial[0]}"
        track = "" if kind == "video" else "<sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack>"
        still = "<stillframe>TRUE</stillframe>" if c.get("still") else ""
        alpha = "<alphatype>straight</alphatype>" if c.get("still") else ""
        n = c["end"] - c["start"]
        return (f'<clipitem id="{c["ids"][kind]}"><name>{escape(c["file"].stem)}</name><enabled>TRUE</enabled><duration>{c["length"]}</duration>{rate}'
                f'<start>{c["start"]}</start><end>{c["end"]}</end><in>{c["inn"]}</in><out>{c["inn"] + n}</out>{still}{alpha}{file_tag(c)}{track}@@{id(c)}@@</clipitem>')

    v = "".join("<track>" + "".join(clip(c, "video") for c in t) + "<enabled>TRUE</enabled><locked>FALSE</locked></track>" for t in videos)
    a = "".join("<track>" + "".join(clip(c, "audio") for c in t) + "<enabled>TRUE</enabled><locked>FALSE</locked></track>" for t in audios)
    for t in videos + audios:
        for i, c in enumerate(t, 1):  # voce e immagine della V1 si muovono insieme
            ids = c["ids"]
            link = "" if len(ids) < 2 else "".join(f"<link><linkclipref>{ids[k]}</linkclipref><mediatype>{k}</mediatype><trackindex>1</trackindex><clipindex>{i}</clipindex></link>" for k in ("video", "audio"))
            v, a = v.replace(f"@@{id(c)}@@", link), a.replace(f"@@{id(c)}@@", link)
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="5"><sequence id="sequence-1"><name>{escape(title)}</name><duration>{total}</duration>{rate}'
            f"<timecode>{rate}<string>00:00:00:00</string><frame>0</frame><displayformat>NDF</displayformat></timecode><media>"
            f"<video><format><samplecharacteristics>{rate}<width>{out['width']}</width><height>{out['height']}</height><pixelaspectratio>square</pixelaspectratio><anamorphic>FALSE</anamorphic><fielddominance>none</fielddominance></samplecharacteristics></format>{v}</video>"
            f"<audio><numOutputChannels>2</numOutputChannels><format><samplecharacteristics><depth>16</depth><samplerate>48000</samplerate></samplecharacteristics></format>{a}</audio>"
            "</media></sequence></xmeml>\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--to")
    a = ap.parse_args()
    p, kit = load_plan(a.project), work_dir(a.project) / "capcut_kit"
    if any(s.get("title") or s.get("cards") or s.get("focus_in_s") for s in p["timeline"]):
        raise StudioError("timeline.py non gestisce title, cards e focus_in_s: per i montage usa il kit di render.py --segments")
    folder = Path(a.to).resolve() if a.to else out_dir(a.project) / "progetto"
    media = folder / "media"
    if media.exists():
        if any(not f.name.startswith(("V1_", "V2_", "V3_", "A2_", "A3_")) for f in media.iterdir()):
            raise StudioError(f"{media} contiene file non creati da questo script: scegli un'altra cartella")
        shutil.rmtree(media)
    media.mkdir(parents=True)
    p["build"] = subs.build(a.project, p)
    v1 = clips_base(p, media)
    v2, sounds = clips_effects(a.project, media) if p["plan"].get("effects") else ([], [])
    v3 = clips_captions(a.project, p, media)
    audios = [v1]
    if p["music"]:
        f = media / "A2_musica.wav"
        shutil.copy2(kit / "music.wav", f)
        n = round(p["duration"] * p["preset"]["output"]["fps"])
        audios.append([dict(file=f, start=0, end=n, inn=0, length=n, video=False, audio=True)])
    title = f"{a.project} modificabile"
    (folder / f"{title}.xml").write_text(xmeml(title, p, [t for t in (v1, v2, v3) if t], audios + sounds), encoding="utf-8")
    shutil.copy2(kit / "subs.srt", folder / "sottotitoli.srt")
    print(f"Progetto: V1 {len(v1)}, V2 {len(v2)}, V3 {len(v3)}, suoni {sum(map(len, sounds))} -> {folder}")


if __name__ == "__main__":
    cli(main)
