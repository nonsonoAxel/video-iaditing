"""Funzioni condivise: percorsi, FFmpeg, validazione del piano, timeline."""
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROGRAM = ROOT / "Programma"
LIBRARY = PROGRAM / "libreria"
FONTS = LIBRARY / "fonts"
STYLES = ROOT / "Stili Video"      # uno stile = una cartella: REGOLE.md, stile.json, inquadrature/
PROJECTS = ROOT / "Progetti"       # un video = una cartella: sorgenti, edit_plan.json, finale/
VIDEO_EXT = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
DRAFT = os.environ.get("MONTA_BOZZA") == "1"  # lo imposta monta.py: stessi script, video piccolo in una cartella a parte
DRAFT_SIDE = 540
CAPCUT = Path(os.environ.get("LOCALAPPDATA", "")) / "CapCut/User Data/Projects/com.lveditor.draft/root_meta_info.json"  # elenco dei progetti: nasce al primo avvio di CapCut

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")


class StudioError(Exception):
    """Errore spiegabile all'utente, senza traceback."""


# Ciò che serve solo al programma: nascosto in Esplora file, così l'utente vede stili, clip e video finiti.
INTERNAL = {
    ROOT: (".git", ".venv", ".tmp", ".gitattributes", ".gitignore", "*.md", "config.json", "Programma", "Condivisione"),
    STYLES: ("Archivio", "*/inquadrature", "*/pacchetto", "*/*.json", "*/*.ps1"),
    PROJECTS: (".gitkeep", "*/analysis", "*/look", "*/zoom", "*/calibration", "*/*.log", "*/edit_plan*.json", "*/tagli_visti.json"),
}


def hide_internals():
    """Solo su Windows e solo nel repo: il pacchetto da condividere resta tutto visibile."""
    if os.name != "nt" or not (ROOT / ".git").exists():
        return
    import ctypes
    for base, patterns in INTERNAL.items():
        for path in (p for pattern in patterns for p in base.glob(pattern)):
            attrs = path.stat().st_file_attributes
            if not attrs & 2:
                ctypes.windll.kernel32.SetFileAttributesW(str(path), attrs | 2)


def cli(main):
    try:
        code = main() or 0
        hide_internals()
        sys.exit(code)
    except StudioError as e:
        print(f"ERRORE: {e}", file=sys.stderr)
        sys.exit(1)


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise StudioError(f"file mancante: {path}")
    except json.JSONDecodeError as e:
        raise StudioError(f"JSON non valido in {path}: {e}")


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")      # Windows non lascia riscrivere un file nascosto: lo si sostituisce
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def rel(path):
    return Path(path).resolve().relative_to(ROOT).as_posix()


def project_dir(name):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise StudioError("il nome progetto può contenere solo lettere, numeri, - e _")
    d = PROJECTS / name
    if not d.is_dir():
        raise StudioError(f"cartella mancante: Progetti/{name}")
    return d


def out_dir(name):
    """Dove escono i video finiti di un progetto."""
    return PROJECTS / name / "finale"


def final_video(name):
    """L'unico video in finale/: quello da pubblicare. Una bozza non finisce mai lì."""
    return work_dir(name) / "bozza.mp4" if DRAFT else out_dir(name) / f"{name}.mp4"


@contextmanager
def temp_dir():
    """Cartella temporanea nel programma. Quelle di tempfile hanno permessi che la sandbox di Codex non può riaprire."""
    d = ROOT / ".tmp" / uuid.uuid4().hex
    d.mkdir(parents=True)
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


def cuts_seen(name, video=""):
    """Ferma chi aggiunge musica, sottotitoli ed effetti a tagli che l'utente non ha ancora visto in CapCut. Vale per tutti gli stili, senza eccezioni."""
    r = subprocess.run([sys.executable, "-X", "utf8", str(PROGRAM / "capcut.py"), name, *([video] if video else []), "--visti"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise StudioError((r.stderr or r.stdout).strip().removeprefix("ERRORE: "))


def work_dir(name):
    """Passaggi intermedi, pesanti: cartella visibile di proposito, si può cancellare e il render la ricrea."""
    d = PROJECTS / name / "File di lavoro"
    return d / "bozza" if DRAFT else d


def base_video(name, plan):
    """Ciò che esce da render.py: già il video finito, oppure la base per effects.py se il piano ha effetti."""
    return work_dir(name) / "senza effetti.mp4" if plan.get("effects") else final_video(name)


def owner_dir(video):
    """Cartella del progetto a cui appartiene un file; per i video esterni una di servizio."""
    parts = Path(video).relative_to(PROJECTS).parts if Path(video).is_relative_to(PROJECTS) else ()
    return PROJECTS / (parts[0] if len(parts) > 1 else "_look")


# ---------------------------------------------------------------- FFmpeg

@lru_cache
def tool(name):
    """Ordine: Programma/ffmpeg/bin nel repo, poi PATH."""
    local = PROGRAM / "ffmpeg" / "bin" / f"{name}.exe"
    found = str(local) if local.exists() else shutil.which(name)
    if not found:
        raise StudioError(f"{name} non trovato: installalo o copialo in Programma/ffmpeg/bin")
    return found


def ffmpeg(args, cwd=None, loglevel="error", check=True):
    cmd = [tool("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-loglevel", loglevel, *map(str, args)]
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode:
        raise StudioError("FFmpeg ha fallito:\n" + r.stderr.strip()[-3000:])
    return r


def filter_args(graph, folder):
    """Grafi lunghi via file: la riga di comando di Windows si ferma a 32k caratteri."""
    if len(graph) < 20000:
        return ["-filter_complex", graph]
    f = Path(folder) / "filter_complex.txt"
    f.write_text(graph, encoding="utf-8")
    return ["-/filter_complex", f]


@lru_cache
def probe(path):
    r = subprocess.run([tool("ffprobe"), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise StudioError(f"ffprobe non legge {path}: {r.stderr.strip()}")
    d = json.loads(r.stdout)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)

    def rate(key):
        n, _, m = (v or {}).get(key, "0/1").partition("/")
        return round(float(n) / float(m or 1), 3) if float(m or 1) else 0.0

    w, h = (v or {}).get("width", 0), (v or {}).get("height", 0)
    rot = next((abs(int(x["rotation"])) for x in (v or {}).get("side_data_list", []) if "rotation" in x), 0)
    if rot in (90, 270):
        w, h = h, w
    return {"duration": float(d["format"].get("duration", 0)), "width": w, "height": h,
            "fps_avg": rate("avg_frame_rate"), "fps_nominal": rate("r_frame_rate"),
            "has_video": v is not None, "has_audio": a is not None,
            "video_duration": float((v or {}).get("duration", 0) or 0),
            "audio_duration": float((a or {}).get("duration", 0) or 0)}


@lru_cache
def encoder_args():
    """Prova davvero NVENC: l'encoder può essere elencato ma non funzionare."""
    r = ffmpeg(["-f", "lavfi", "-i", "color=s=640x360:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"], check=False)
    if r.returncode == 0:
        return ("-c:v", "h264_nvenc", "-preset", "p4", "-tune", "hq", "-rc", "vbr", "-cq", "19", "-b:v", "0",
                "-maxrate", "40M", "-bufsize", "80M", "-profile:v", "high", "-pix_fmt", "yuv420p")
    print("AVVISO: h264_nvenc non disponibile, uso libx264 (più lento).", file=sys.stderr)
    return ("-c:v", "libx264", "-preset", "medium", "-crf", "18", "-profile:v", "high", "-pix_fmt", "yuv420p")


GPU_DEVICE = ("-init_hw_device", "vulkan=vk:0", "-filter_hw_device", "vk")


@lru_cache
def gpu():
    """Filtri sulla scheda video (Vulkan): li prova davvero; se manca, il lavoro resta sul processore."""
    r = ffmpeg([*GPU_DEVICE, "-f", "lavfi", "-i", "color=s=640x360:d=0.1", "-vf", f"format=yuv420p,hwupload,{gpu_scale(1280, 720)},gblur_vulkan=sigma=3,"
                "hwdownload,format=yuv420p", "-f", "null", "-"], check=False)
    if r.returncode:
        print("AVVISO: filtri sulla scheda video non disponibili, uso il processore (più lento).", file=sys.stderr)
    return r.returncode == 0


@lru_cache
def gpu_decode():
    """Opzioni da mettere prima di -i per decodificare con la scheda NVIDIA; vuote se non c'è. I formati che non regge passano da soli al processore."""
    r = ffmpeg(["-init_hw_device", "cuda=cu", "-f", "lavfi", "-i", "color=s=64x64:d=0.1", "-f", "null", "-"], check=False)
    return ("-hwaccel", "cuda") if r.returncode == 0 else ()


def gpu_scale(w, h, extra=""):
    """Ridimensiona sulla scheda video; il fotogramma deve essere già stato caricato con hwupload."""
    return (f"libplacebo=w={w}:h={h}:upscaler=lanczos:downscaler=lanczos:format=yuv420p:colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv{extra}")


# ---------------------------------------------------------------- Piano

def style_dir(name):
    """Cartella dello stile: prima quelli in uso, poi l'archivio."""
    for d in (STYLES / name, STYLES / "Archivio" / name):
        if (d / "stile.json").is_file():
            return d
    found = sorted(f.parent.name for f in STYLES.rglob("stile.json"))
    raise StudioError(f"stile '{name}' inesistente. Disponibili: {', '.join(found)}")


def load_preset(name):
    return load_json(style_dir(name) / "stile.json")


def scale_output(preset, profile, used):
    """Risoluzione finale: lato corto di almeno output.min_short_side e, con match_source, quella della sorgente più grande.
    I pixel del preset restano il disegno di riferimento: qui si riscalano quelli che servono al video."""
    out = preset["output"]
    k = max(1.0, out.get("min_short_side", 0) / min(out["width"], out["height"]))
    for layout, info in used if out.get("match_source") else ():
        for r in preset["layouts"][layout]["regions"]:
            _, _, w, h = region_rect(r["region"], profile, info)
            k = max(k, min(w / r["dst"][2], h / r["dst"][3]))
    if DRAFT:
        k = min(1.0, DRAFT_SIDE / min(out["width"], out["height"]))
    if k == 1:
        return preset, k
    px = lambda v: round(v * k / 2) * 2
    layouts = {n: {**l, "regions": [{**r, "dst": [px(v) for v in r["dst"]]} for r in l["regions"]],
                   **({"blur": l["blur"] * k} if l.get("blur") else {})} for n, l in preset["layouts"].items()}
    return {**preset, "layouts": layouts, "output": {**out, "width": px(out["width"]), "height": px(out["height"]), "scale": k}}, k


def load_profile(style, name):
    return load_json(style_dir(style) / "inquadrature" / f"{name}.json")


def region_rect(region, profile, info):
    """Rettangolo in pixel della sorgente, riscalato dalla risoluzione di calibrazione."""
    if region == "frame":
        return 0, 0, info["width"], info["height"]
    rect = (profile or {}).get("regions", {}).get(region)
    if not rect:
        raise StudioError(f"il profilo non definisce la regione '{region}'")
    rw, rh = profile["reference"]
    sx, sy = info["width"] / rw, info["height"] / rh
    x, y, w, h = rect
    x, y, w, h = (int(round(v / 2)) * 2 for v in (x * sx, y * sy, w * sx, h * sy))
    if w < 2 or h < 2 or x < 0 or y < 0 or x + w > info["width"] or y + h > info["height"]:
        raise StudioError(f"regione '{region}' fuori dal quadro {info['width']}x{info['height']}: {rect}")
    return x, y, w, h


def resolve_anchor(anchor, timeline, what):
    """Ancora -> secondi sulla timeline finale. Fallisce se il punto è stato tagliato."""
    if "segment_id" in anchor:
        s = next((s for s in timeline if s["id"] == anchor["segment_id"]), None)
        if not s:
            raise StudioError(f"{what}: segmento '{anchor['segment_id']}' inesistente")
        if anchor["offset_s"] >= s["duration"]:
            raise StudioError(f"{what}: offset {anchor['offset_s']}s oltre la fine di '{s['id']}' ({s['duration']:.2f}s)")
        return s["t0"] + anchor["offset_s"]
    hits = [s for s in timeline if s["source"] == anchor["source"]
            and s["start"] <= anchor["source_time"] < s["start"] + s["src_len"]]
    if not hits:
        raise StudioError(f"{what}: {anchor['source']}@{anchor['source_time']}s non è in nessun segmento (tagliato?)")
    if len(hits) > 1:
        raise StudioError(f"{what}: {anchor['source']}@{anchor['source_time']}s compare in più segmenti, usa segment_id")
    return hits[0]["t0"] + (anchor["source_time"] - hits[0]["start"]) / hits[0]["speed"]


def effect_duration(d, given):
    """Secondi di un effetto già unito ai valori dello stile. Un gruppo di bandiere dura fino a hold_s dopo l'ultima."""
    if d["type"] == "flags" and not given and d.get("hold_s"):
        return max(d.get("delays") or [.35 * (len(d["codes"]) - 1)]) + d["hold_s"]
    return d.get("duration", 1.0)


def expand_effects(effects, cfg, timeline, full_cam_s=4.0):
    """[(indice, effetto, spostamento in secondi)]. 'reveal' diventa attesa lenta, colpo sulla rivelazione, lampo, scossa e scritta.
    Se subito dopo c'è la webcam a tutto schermo ('faccia') è lei il colpo sul viso: niente zoom prima."""
    out = []
    for i, e in enumerate(effects or []):
        if e["type"] != "reveal":
            out.append((i, e, 0.0))
            continue
        d, a = {**cfg.get("defaults", {}).get("reveal", {}), **e}, e["anchor"]
        lead, last, t = d.get("lead_s", 1.6), d.get("duration", 1.8), resolve_anchor(a, timeline, f"effects[{i}] reveal")
        if not any(s["layout"] == "faccia" and -s["duration"] < s["t0"] - t < full_cam_s for s in timeline):
            out += [(i, {"type": "zoom", "anchor": a, "amount": d.get("slow", 1.15), "attack_s": lead, "duration": lead}, -lead),
                    (i, {"type": "zoom", "anchor": a, "amount": d.get("amount", 1.4), "attack_s": 0.15, "duration": last}, 0.0)]
        out += [(i, {"type": "flash", "anchor": a, "color": d.get("color", "#ff0000"), "strength": d.get("strength", 0.5), "sound": None}, 0.0),
                (i, {"type": "shake", "anchor": a, "sound": d.get("sound"), "gain_db": d.get("gain_db", 0)}, 0.0)]
        if d.get("text"):
            out.append((i, {"type": "text", "anchor": a, "text": d["text"], "color": d.get("color", "#ff0000"), "duration": last, "sound": None}, 0.0))
    return out


def load_plan(name):
    """Valida schema e coerenza; restituisce tutto ciò che serve a sottotitoli e render."""
    import jsonschema
    plan = load_json(project_dir(name) / "edit_plan.json")
    schema = load_json(PROGRAM / "edit_plan.schema.json")
    errs = sorted(jsonschema.Draft202012Validator(schema).iter_errors(plan), key=lambda e: list(e.path))
    if errs:
        raise StudioError("edit_plan.json non rispetta lo schema:\n" + "\n".join(
            f"  - {'/'.join(map(str, e.path)) or '(radice)'}: {e.message}" for e in errs[:15]))
    problems = []
    if plan["project"] != name:
        problems.append(f"project è '{plan['project']}' ma la cartella è '{name}'")
    preset = load_preset(plan["preset"])
    profile = load_profile(plan["preset"], plan["profile"]) if "profile" in plan else None
    if profile and not profile.get("calibrated"):
        print(f"AVVISO: il profilo '{plan['profile']}' non è calibrato, i crop sono indicativi.", file=sys.stderr)

    sources = {}
    for s in plan["sources"]:
        path = ROOT / s["file"]
        if s["id"] in sources:
            problems.append(f"sorgente duplicata: {s['id']}")
        elif not path.is_file():
            problems.append(f"sorgente mancante: {s['file']}")
        else:
            sources[s["id"]] = {"path": path, **probe(path)}

    fps, timeline, frames, ids = preset["output"]["fps"], [], 0, set()
    for s in plan["segments"]:
        src = sources.get(s["source"])
        if s["id"] in ids:
            problems.append(f"segmento duplicato: {s['id']}")
        ids.add(s["id"])
        if s["layout"] not in preset["layouts"]:
            problems.append(f"{s['id']}: layout '{s['layout']}' non è in {plan['preset']} ({', '.join(preset['layouts'])})")
        if not src:
            problems.append(f"{s['id']}: sorgente '{s['source']}' non disponibile")
        elif s["end"] > src["duration"] + 0.05:
            problems.append(f"{s['id']}: end {s['end']}s oltre la durata {src['duration']:.2f}s")
        if s.get("focus_in_s") and (not timeline or s["focus_in_s"] > s["start"] or s.get("speed", 1) != 1
                                    or 2 * s["focus_in_s"] > s["end"] - s["start"] + s["focus_in_s"]):
            problems.append(f"{s['id']}: focus_in_s richiede un segmento prima, velocità 1 e {s['focus_in_s']}s liberi prima e dopo start")
        # Durata in frame interi: video, audio e sottotitoli condividono gli stessi confini.
        speed = s.get("speed", 1)
        n = round((s["end"] - s["start"]) / speed * fps)
        if n < 2:
            problems.append(f"{s['id']}: end deve seguire start di almeno 2 frame")
            continue
        timeline.append({**s, "frames": n, "duration": n / fps, "speed": speed, "src_len": n / fps * speed,
                         "t0": frames / fps})
        frames += n
    if problems:
        raise StudioError("edit_plan.json non coerente:\n" + "\n".join(f"  - {p}" for p in problems))

    for s in timeline:
        for r in preset["layouts"][s["layout"]]["regions"]:
            region_rect(r["region"], profile, sources[s["source"]])

    design = preset
    preset, k = scale_output(design, profile, {(s["layout"], s["source"]): (s["layout"], sources[s["source"]]) for s in timeline}.values())

    library = {i["id"]: i for i in load_json(LIBRARY / "manifest.json")["items"]}
    placed = {"sfx": [], "overlays": []}
    for kind, typ in (("sfx", "sfx"), ("overlays", "overlay")):
        for i, e in enumerate(plan.get(kind, [])):
            what, item = f"{kind}[{i}] {e['library_id']}", library.get(e["library_id"])
            if not item or item["type"] != typ:
                raise StudioError(f"{what}: non è un {typ} di libreria/manifest.json")
            path = LIBRARY / item["file"]
            if not path.is_file():
                raise StudioError(f"{what}: file mancante libreria/{item['file']}")
            if kind == "overlays":
                e = {**e, "x": round(e["x"] * k), "y": round(e["y"] * k), "width": round(e["width"] * k / 2) * 2}
            placed[kind].append({**e, "item": item, "path": path, "t": resolve_anchor(e["anchor"], timeline, what)})
    music = plan.get("music")
    if music:
        path, start = ROOT / music["file"], music.get("start", 0)
        if not path.is_file():
            raise StudioError(f"music: file mancante {music['file']}")
        length = float(subprocess.run([tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                      str(path)], capture_output=True, text=True, check=True).stdout)
        if start + frames / fps > length:
            raise StudioError(f"music: da {start}s restano {length - start:.1f}s di brano, il video dura {frames / fps:.1f}s")
        music = {**music, "path": path, "start": start}
    return {"plan": plan, "preset": preset, "music": music, "design": design, "profile": profile, "sources": sources,
            "timeline": timeline, "duration": frames / fps, **placed}


# ---------------------------------------------------------------- Layout

def layout_filter(src, dst, layout, profile, info, out, tag, on_gpu=False):
    """Compone le regioni di un layout. Usato sia dal render sia dall'anteprima di calibrazione. on_gpu vuole GPU_DEVICE nel comando."""
    W, H, regions = out["width"], out["height"], layout["regions"]
    parts = [f"[{src}]split={len(regions)}" + "".join(f"[{tag}r{i}]" for i in range(len(regions)))]
    for i, r in enumerate(regions):
        x, y, w, h = region_rect(r["region"], profile, info)
        dx, dy, dw, dh = r["dst"]
        crop, fit = f"[{tag}r{i}]crop={w}:{h}:{x}:{y}", r.get("fit", "cover")
        cover = f"scale={dw}:{dh}:force_original_aspect_ratio=increase:flags=lanczos:out_range=tv,crop={dw}:{dh}"
        contain = f"scale={dw}:{dh}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos:out_range=tv"
        if on_gpu and fit in ("cover", "contain"):
            parts.append(f"{crop},setsar=1,format=yuv420p,hwupload,{gpu_scale(dw, dh, f':fit_mode={fit}:fillcolor=black')},"
                         f"hwdownload,format=yuv420p,setsar=1[{tag}s{i}]")
        elif fit == "cover":
            parts.append(f"{crop},{cover},setsar=1,format=yuv420p[{tag}s{i}]")
        elif fit == "contain":
            parts.append(f"{crop},{contain},pad={dw}:{dh}:-1:-1,setsar=1,format=yuv420p[{tag}s{i}]")
        elif fit == "blur":
            parts.append(f"{crop},split[{tag}bg{i}][{tag}fg{i}]")
            parts.append(f"[{tag}bg{i}]scale={dw // 8}:{dh // 8}:force_original_aspect_ratio=increase:out_range=tv,"
                         f"crop={dw // 8}:{dh // 8},gblur={6 * out.get('scale', 1)},eq=brightness=-0.12,scale={dw}:{dh},setsar=1[{tag}bb{i}]")
            parts.append(f"[{tag}fg{i}]{contain},setsar=1[{tag}ff{i}]")
            parts.append(f"[{tag}bb{i}][{tag}ff{i}]overlay=(W-w)/2:(H-h)/2,format=yuv420p[{tag}s{i}]")
        else:
            raise StudioError(f"fit sconosciuto: {fit}")
        if i == 0:
            parts.append(f"[{tag}s0]pad={W}:{H}:{dx}:{dy}:black[{tag}c0]")
        else:
            parts.append(f"[{tag}c{i - 1}][{tag}s{i}]overlay={dx}:{dy}[{tag}c{i}]")
    parts.append(f"[{tag}c{len(regions) - 1}]setsar=1,format=yuv420p[{dst}]")
    return ";".join(parts)
