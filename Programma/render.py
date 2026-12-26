"""Stadio 3b: valida il piano, genera i sottotitoli e renderizza master e kit CapCut.

  python Programma/render.py NOME                 finale/NOME.mp4 (con effetti nel piano: base in File di lavoro/) + capcut_kit
  python Programma/render.py NOME --segments      aggiunge i singoli segmenti con margine per CapCut
  python Programma/render.py NOME --check         valida soltanto
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import time
from concurrent.futures import ThreadPoolExecutor

import subs
from common import FONTS, GPU_DEVICE, IMAGE_EXT, StudioError, base_video, cli, encoder_args, ffmpeg, filter_args, gpu, gpu_decode, gpu_scale, layout_filter, load_plan, rel, work_dir

SEEK_MARGIN = 2.0
CACHE_VERSION = 2  # da aumentare se cambia il modo in cui si tagliano i segmenti
AFORMAT = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"


def seg_input(s, src):
    """Seek vicino al segmento, poi trim esatto nel grafo: evita di decodificare tutta la sorgente ogni volta."""
    seek = max(0.0, s["start"] - SEEK_MARGIN)
    return seek, [*(GPU_DEVICE if gpu() else ()), *gpu_decode(), "-threads", "4", "-ss", f"{seek:.6f}", "-t", f"{s['start'] - seek + s['src_len'] + 1:.6f}", "-i", src["path"]]


def seg_audio(s, src, idx, seek, dst, look={}):
    samples, a = round(s["duration"] * 48000), s["start"] - seek
    tail = f"apad=whole_len={samples},atrim=end_sample={samples},asetpts=N/SR/TB[{dst}]"
    if not src["has_audio"]:
        return f"anullsrc=r=48000:cl=stereo,atrim=end_sample={samples},aformat=sample_fmts=fltp[{dst}]"
    gain = f"volume={s['gain_db']}dB," if s.get("gain_db") else ""
    # Rallenty: il suono scende di tono insieme alla velocità, e la durata resta esatta
    slow = f"asetrate={round(48000 * s['speed'])},aresample=48000," if s["speed"] != 1 else ""
    fade = min(0.008, s["duration"] / 4)  # micro-dissolvenza contro i click sui tagli
    muffle = f"lowpass=f={look['lowpass_hz']},lowpass=f={look['lowpass_hz']}," if look.get("lowpass_hz") else ""
    fade_in, fade_out = max(fade, look.get("fade_in_s", 0)), max(fade, look.get("audio_fade_out_s", 0))
    return (f"[{idx}:a:0]atrim=start={a:.6f}:end={a + s['src_len']:.6f},asetpts=PTS-{a:.6f}/TB,"
            f"aresample=48000:async=1:first_pts=0,aformat=sample_fmts=fltp:channel_layouts=stereo,{slow}{gain}{muffle}"
            f"afade=t=in:d={fade_in},afade=t=out:st={s['duration'] - fade_out:.6f}:d={fade_out},{tail}")


def seg_video(s, p, idx, seek, dst, tag):
    out, src, a = p["preset"]["output"], p["sources"][s["source"]], s["start"] - seek
    fps, n = out["fps"], s["frames"]
    # Si sottrae l'inizio esatto del taglio e non STARTPTS: con sorgenti VFR il primo fotogramma può
    # arrivare in ritardo e STARTPTS anticiperebbe tutto il video rispetto all'audio.
    parts = [f"[{idx}:v:0]trim=start={a:.6f}:end={a + s['src_len']:.6f},setpts=(PTS-{a:.6f}/TB)/{s['speed']},"
             f"fps={fps}:start_time=0,tpad=stop_mode=clone:stop=-1,trim=end_frame={n + 8},setpts=round(N/{fps}/TB)[{tag}n]",
             layout_filter(f"{tag}n", f"{tag}l", p["preset"]["layouts"][s["layout"]], p["profile"], src, out, tag, gpu())]
    z = s.get("zoom")
    if z and z["scale"] > 1:
        W, H, k = out["width"], out["height"], z["scale"]
        cx, cy = z.get("cx", 0.5), z.get("cy", 0.5)
        size = f"format=yuv420p,hwupload,{gpu_scale(W, H)},hwdownload" if gpu() else f"scale={W}:{H}:flags=lanczos"
        parts.append(f"[{tag}l]crop=w='trunc({W}/{k}/2)*2':h='trunc({H}/{k}/2)*2':x='clip({cx}*iw-ow/2,0,iw-ow)':"
                     f"y='clip({cy}*ih-oh/2,0,ih-oh)',{size},format=yuv420p,setsar=1[{dst}]")
    else:
        parts.append(f"[{tag}l]null[{dst}]")
    look = p["preset"]["layouts"][s["layout"]]  # effetti facoltativi del layout, usati dall'intro
    W, H, blur = out["width"], out["height"], look.get("blur", 0) / 2
    soft = (f"format=yuv420p,hwupload,{gpu_scale(W // 4 * 2, H // 4 * 2)},gblur_vulkan=sigma={blur}:size={min(127, int(blur * 6) | 1)},{gpu_scale(W, H)},"
            "hwdownload,format=yuv420p" if gpu() else f"scale=iw/2:-2,gblur=sigma={blur},scale={W}:{H}:flags=bicubic")
    extra = ([soft] if blur else []) + (
        [f"eq=brightness={look['brightness']}"] if look.get("brightness") else []) + (
        [f"fade=t=in:d={look['fade_in_s']}"] if look.get("fade_in_s") else [])
    if extra:
        parts[-1] = parts[-1].removesuffix(f"[{dst}]") + "," + ",".join(extra) + f",setsar=1,format=yuv420p[{dst}]"
    # Margine di 8 fotogrammi (copie dell'ultimo) per i filtri della scheda; il taglio esatto è qui
    parts[-1] = parts[-1].removesuffix(f"[{dst}]") + f",trim=end_frame={n}[{dst}]"
    return ";".join(parts)


def cut_encoder():
    """Quasi senza perdita, per i pezzi intermedi."""
    if "h264_nvenc" in encoder_args():
        return ["-c:v", "h264_nvenc", "-preset", "p1", "-rc", "constqp", "-qp", "12", "-bf", "0"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "12"]


def cut_all(p):
    """Taglia ogni segmento in un file intermedio quasi senza perdita, in parallelo.
    Il nome è l'impronta di tutto ciò che lo determina: a un nuovo render si rifanno solo i pezzi cambiati."""
    cache = p["build"] / "cache"
    cache.mkdir(exist_ok=True)
    nvenc, enc = "h264_nvenc" in encoder_args(), cut_encoder()

    def cut(s):
        src = p["sources"][s["source"]]
        layout = p["preset"]["layouts"][s["layout"]]
        key = [CACHE_VERSION, str(src["path"]), src["path"].stat().st_mtime_ns, s["start"], s["frames"], s["speed"], s.get("zoom"),
               s.get("gain_db"), layout["regions"], (p["profile"] or {}).get("regions"), (p["profile"] or {}).get("reference"),
               p["preset"]["output"], nvenc, gpu()]
        extra = {k: v for k, v in layout.items() if k in ("blur", "brightness", "fade_in_s", "lowpass_hz", "audio_fade_out_s")}
        if extra:
            key.append(extra)
        out = cache / (hashlib.sha1(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16] + ".mkv")
        if not out.exists():
            seek, args = seg_input(s, src)
            tmp = out.with_suffix(".part.mkv")
            ffmpeg([*args, "-filter_complex", seg_video(s, p, 0, seek, "v", "g") + ";" + seg_audio(s, src, 0, seek, "a", layout),
                    "-map", "[v]", "-map", "[a]", *enc, "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", tmp])
            tmp.replace(out)
            return out, True
        return out, False

    with ThreadPoolExecutor(5) as pool:
        done = list(pool.map(cut, p["timeline"]))
    keep = {f for f, _ in done}
    for f in cache.glob("*.mkv"):
        if f not in keep:
            f.unlink()
    print(f"Tagli: {sum(new for _, new in done)} nuovi, {sum(not new for _, new in done)} già pronti")
    return [f for f, _ in done]


def focus_clip(p, s):
    """Il pezzo a cavallo del taglio, da focus_in_s prima a focus_in_s dopo: serve alla messa a fuoco in entrata."""
    fps, n = p["preset"]["output"]["fps"], round(s["focus_in_s"] * p["preset"]["output"]["fps"])
    d, src = n / fps, p["sources"][s["source"]]
    w = {**s, "start": s["start"] - d, "frames": 2 * n, "duration": 2 * d, "src_len": 2 * d}
    seek, args = seg_input(w, src)
    out = p["build"] / f"focus_{s['id']}.mkv"
    ffmpeg([*args, "-filter_complex", seg_video(w, p, 0, seek, "v", "g"), "-map", "[v]", *cut_encoder(), "-pix_fmt", "yuv420p", out])
    return out, d


def loudness_gain(files, cfg):
    """Guadagno costante che porta l'insieme dei file al loudness obiettivo: niente pompaggio."""
    inputs = [a for f in files for a in ("-vn", "-i", f)]
    graph = "".join(f"[{i}:a]" for i in range(len(files))) + f"concat=n={len(files)}:v=0:a=1,ebur128[m]"
    log = ffmpeg([*inputs, "-filter_complex", graph, "-map", "[m]", "-f", "null", "-"], loglevel="info").stderr
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", log)
    lufs = float(found[-1]) if found else -70.0
    return 0.0 if lufs <= -69 else max(-cfg["max_gain_db"], min(cfg["max_gain_db"], cfg["target_lufs"] - lufs))


def gains(p, files):
    """Uno solo per tutto il video, oppure uno per clip sorgente nei collage (audio.per_source).
    Un layout con target_lufs (l'intro) ha un volume suo e non sposta quello degli altri."""
    cfg, tl = p["preset"]["audio"], p["timeline"]
    own = {i: p["preset"]["layouts"][s["layout"]].get("target_lufs") for i, s in enumerate(tl)}
    own = {i: loudness_gain([files[i]], {**cfg, "target_lufs": t}) for i, t in own.items() if t is not None}
    if own:
        rest = [i for i in range(len(tl)) if i not in own]
        base = gains({**p, "timeline": [tl[i] for i in rest]}, [files[i] for i in rest])
        return [own[i] if i in own else base[rest.index(i)] for i in range(len(tl))]
    if not cfg.get("per_source"):
        g = loudness_gain(files, cfg)
        print(f"Volume: {g:+.1f} dB")
        return [g] * len(tl)
    ids = list(dict.fromkeys(s["source"] for s in tl))
    with ThreadPoolExecutor(6) as pool:
        by = dict(zip(ids, pool.map(lambda k: loudness_gain([f for f, s in zip(files, tl) if s["source"] == k], cfg), ids)))
    print("Volume per clip: " + ", ".join(f"{k} {g:+.0f}" for k, g in by.items()) + " dB")
    return [by[s["source"]] for s in tl]


def render(p, name):
    out, dur, tl = p["preset"]["output"], p["duration"], p["timeline"]
    kit = work_dir(name) / "capcut_kit"
    inputs, graph, count = [], [], 0
    files = cut_all(p)
    for i, (f, g) in enumerate(zip(files, gains(p, files))):
        inputs += ["-vn", "-i", f]
        graph.append(f"[{i}:a]volume={g:.2f}dB,aformat=sample_fmts=fltp[a{i}]")
        count += 1
    # Il video entra come un file solo: un'unica decodifica sulla scheda, anche con cento pezzi
    pieces = p["build"] / "pezzi.txt"
    pieces.write_text("".join(f"file 'cache/{f.name}'\n" for f in files), encoding="utf-8")
    inputs += [*gpu_decode(), "-f", "concat", "-an", "-i", pieces]
    graph.append(f"[{count}:v]setpts=round(N/{out['fps']}/TB),fps={out['fps']},format=yuv420p[vcat];"
                 + "".join(f"[a{i}]" for i in range(len(tl))) + f"concat=n={len(tl)}:v=0:a=1[acat]")
    count += 1

    last = "vcat"
    for i, s in enumerate(tl):
        if not s.get("focus_in_s"):
            continue
        # Il segmento entra già sfocato in dissolvenza sul precedente, poi va a fuoco: due livelli di
        # sfocatura che svaniscono uno dopo l'altro, perché gblur non può cambiare forza nel tempo.
        clip, d = focus_clip(p, s)
        prev = p["preset"]["layouts"][tl[i - 1]["layout"]]
        blur, t = prev.get("blur", 9 * out.get("scale", 1)), s["t0"] - d
        inputs += ["-i", clip]
        size = f"scale={out['width']}:{out['height']}:flags=bicubic,format=yuva420p"
        graph.append(f"[{count}:v]split[fa{i}][fb{i}];"
                     f"[fa{i}]scale=iw/2:-2,gblur=sigma={blur * 0.2},{size},trim=start={d:.4f},"
                     f"fade=t=out:st={d * 1.5:.4f}:d={d * 0.45:.4f}:alpha=1,setpts=PTS+{t:.4f}/TB[fl{i}];"
                     f"[fb{i}]scale=iw/2:-2,gblur=sigma={blur / 2},eq=brightness={prev.get('brightness', 0)},{size},"
                     f"fade=t=in:st=0:d={d:.4f}:alpha=1,fade=t=out:st={d:.4f}:d={d * 0.7:.4f}:alpha=1,setpts=PTS+{t:.4f}/TB[fh{i}];"
                     f"[{last}][fl{i}]overlay=eof_action=pass:enable='gte(t,{s['t0'] - 0.001:.4f})'[fx{i}];"
                     f"[fx{i}][fh{i}]overlay=eof_action=pass:enable='gte(t,{t - 0.001:.4f})',format=yuv420p[fz{i}]")
        last, count = f"fz{i}", count + 1
    for k, o in enumerate(p["overlays"]):
        t, d = o["t"], min(o["duration"], dur - o["t"])
        if o["path"].suffix.lower() in IMAGE_EXT:
            inputs += ["-loop", "1", "-framerate", out["fps"], "-t", f"{d:.4f}"]
        else:
            inputs += ["-stream_loop", "-1", "-t", f"{d:.4f}"]
            if o["path"].suffix.lower() == ".webm":
                inputs += ["-c:v", "libvpx-vp9"]  # il decoder predefinito ignora il canale alpha
        inputs += ["-i", o["path"]]
        graph.append(f"[{count}:v]format=yuva420p,scale={o['width']}:-2,setpts=PTS-STARTPTS+{t:.4f}/TB[ov{k}]")
        graph.append(f"[{last}][ov{k}]overlay={o['x']}:{o['y']}:eof_action=pass:enable='between(t,{t:.4f},{t + d:.4f})'[vo{k}]")
        last, count = f"vo{k}", count + 1

    total = round(dur * 48000)
    graph.append("[acat]anull[voice]")
    mix, maps_extra = "[voice]anull[mix]", []
    if p["sfx"]:
        names = []
        for k, e in enumerate(p["sfx"]):
            inputs += ["-i", e["path"]]
            g = e["item"].get("default_gain_db", 0) + e.get("gain_db", 0)
            graph.append(f"[{count}:a:0]{AFORMAT},volume={g}dB,adelay={round(e['t'] * 48000)}S:all=1[x{k}]")
            names.append(f"[x{k}]")
            count += 1
        graph.append("".join(names) + (f"amix=inputs={len(names)}:normalize=0:duration=longest," if len(names) > 1 else "")
                     + f"apad=whole_len={total},atrim=end_sample={total},asplit[fx][fxstem]")
        graph.append("[voice]asplit[vmix][vstem]")
        mix = "[vmix][fx]amix=inputs=2:normalize=0:duration=first[mix]"
        maps_extra = ["-map", "[vstem]", "-c:a", "pcm_s16le", kit / "voice.wav",
                      "-map", "[fxstem]", "-c:a", "pcm_s16le", kit / "sfx.wav"]
    if p["music"] and not p["sfx"]:  # la voce da sola serve a regolare la musica in CapCut
        graph.append("[voice]asplit[vdry][vstem]")
        mix, maps_extra = "[vdry]anull[mix]", ["-map", "[vstem]", "-c:a", "pcm_s16le", kit / "voice.wav"]
    graph.append(mix)
    if p["music"]:
        m, fo = p["music"], p["music"].get("fade_out_s", 0.8)
        cut = p["build"] / "music.wav"
        ffmpeg(["-ss", m["start"], "-t", f"{dur:.4f}", "-i", m["path"], "-vn", "-af", AFORMAT, "-c:a", "pcm_f32le", cut])
        g = loudness_gain([cut], {"max_gain_db": 60, "target_lufs": p["preset"]["audio"]["target_lufs"] - m.get("below_voice_db", 12)})
        print(f"Musica: {g:+.1f} dB")
        inputs += ["-i", cut]
        graph[-1] = graph[-1].replace("[mix]", "[dry]")
        graph.append(f"[{count}:a:0]{AFORMAT},volume={g:.2f}dB" + (f",afade=t=out:st={max(0, dur - fo):.4f}:d={fo}" if fo else "")
                     + f",apad=whole_len={total},atrim=end_sample={total},asplit[mu][mustem];"
                     "[dry][mu]amix=inputs=2:normalize=0:duration=first[mix]")
        maps_extra += ["-map", "[mustem]", "-c:a", "pcm_s16le", kit / "music.wav"]
        count += 1
    fade = p["preset"].get("outro_fade_s", 0)
    if fade:
        graph.append(f"[{last}]fade=t=out:st={dur - fade:.4f}:d={fade}[vfade];[mix]afade=t=out:st={dur - fade:.4f}:d={fade}[mixf]")
        last = "vfade"
    limit = 10 ** (p["preset"]["audio"]["limit_db"] / 20)
    # level=false: altrimenti alimiter rialza da solo il volume; latency=true compensa il suo ritardo
    graph.append(f"[{'mixf' if fade else 'mix'}]alimiter=limit={limit:.4f}:level=false:latency=true,aresample=48000,asplit[am][ac]")
    fonts = os.path.relpath(FONTS, p["build"]).replace("\\", "/")
    graph.append(f"[{last}]split[vm][vc];[vm]ass=subs.ass:fontsdir={fonts},format=yuv420p[vsub]")

    video = encoder_args()
    if p["plan"].get("effects"):  # base di passaggio: preset veloce e più bit, la compressione buona la fa effects.py
        video = [{"p4": "p1", "40M": "80M", "80M": "160M"}.get(v, v) for v in video]
    enc = [*video, "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart"]
    master = base_video(name, p["plan"])
    master.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg([*inputs, *filter_args(";".join(graph), p["build"]),
            "-map", "[vsub]", "-map", "[am]", *enc, master, "-map", "[vc]", "-map", "[ac]", *enc, kit / "clean.mp4", *maps_extra],
           cwd=p["build"])
    return master


def export_segments(p, name, margin=0.5):
    """Un file per segmento, con margine prima e dopo, per ritoccare i tagli in CapCut."""
    folder, fps = work_dir(name) / "capcut_kit" / "segments", p["preset"]["output"]["fps"]
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    def export(job):
        i, s = job
        src = p["sources"][s["source"]]
        a, b = max(0.0, s["start"] - margin), min(src["duration"], s["start"] + s["src_len"] + margin)
        n = max(2, int((b - a) / s["speed"] * fps))
        w = {**s, "start": a, "frames": n, "duration": n / fps, "src_len": n / fps * s["speed"]}
        seek, args = seg_input(w, src)
        graph = seg_video(w, p, 0, seek, "v", "g") + ";" + seg_audio(w, src, 0, seek, "a", p["preset"]["layouts"][s["layout"]])
        ffmpeg([*args, "-filter_complex", graph, "-map", "[v]", "-map", "[a]", *encoder_args(),
                "-c:a", "aac", "-b:a", "192k", folder / f"{i:02d}_{s['id']}.mp4"])

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(export, enumerate(p["timeline"], 1)))
    print(f"Segmenti: {len(p['timeline'])} file con {margin}s di margine -> {rel(folder)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--segments", action="store_true")
    a = ap.parse_args()
    p = load_plan(a.project)
    print(f"Piano valido: {len(p['timeline'])} segmenti, {p['duration']:.2f}s, "
          f"{p['preset']['output']['width']}x{p['preset']['output']['height']}")
    if a.check:
        return
    p["build"] = subs.build(a.project, p)
    t = time.time()
    master = render(p, a.project)
    print(f"Render in {time.time() - t:.1f}s ({encoder_args()[1]}) -> {rel(master)}")
    if a.segments:
        export_segments(p, a.project)


if __name__ == "__main__":
    cli(main)
