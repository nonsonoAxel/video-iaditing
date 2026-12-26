"""Stadio 4 (facoltativo): applica gli "effects" di edit_plan.json sopra il montaggio già renderizzato.

  python Programma/effects.py NOME                       Progetti/NOME/finale/NOME.mp4
  python Programma/effects.py NOME --photos 8.3,19.2     solo un foglio di anteprima in Progetti/NOME/look/

Parte da capcut_kit/clean.mp4, quindi prima serve render.py. I sottotitoli restano sempre sopra gli effetti.
Tipi: flag, flags, icon, text, flash, zoom, shake, reveal, snow, warm. Valori predefiniti e suoni: "effects" in stile.json.
"""
import argparse
import math
import os
import subprocess
import time
import wave
from collections import deque
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import subs
from common import FONTS, LIBRARY, StudioError, cli, encoder_args, expand_effects, ffmpeg, effect_duration, final_video, gpu_decode, load_json, load_plan, probe, project_dir, rel, resolve_anchor, tool, work_dir

DIRS = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1), "top-left": (-1, -.8), "top-right": (1, -.8)}


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def back(x):
    x = min(1.0, x) - 1
    return 1 + 2.2 * x ** 3 + 1.2 * x ** 2


def rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


# ---------------------------------------------------------------- Immagini (BGRA float, premoltiplicate, 1,5 px per pixel del disegno)

def premult(img):
    a = np.asarray(img.convert("RGBA"), np.float32)[..., [2, 1, 0, 3]].copy()
    a[..., :3] *= a[..., 3:] / 255
    return a


def with_shadow(img, pad=70, blur=20, drop=22, dark=.55):
    out = np.zeros((img.height + 2 * pad, img.width + 2 * pad, 4), np.float32)
    s = premult(img)
    out[pad + drop:pad + drop + img.height, pad:pad + img.width, 3] = s[..., 3] * dark
    out = cv2.GaussianBlur(out, (0, 0), blur)
    r = out[pad:pad + img.height, pad:pad + img.width]
    r[:] = r * (1 - s[..., 3:] / 255) + s
    return out


def flag_sprite(code):
    f = LIBRARY / "flags" / f"{code}.png"
    if not f.is_file():
        raise StudioError(f"bandiera '{code}' assente in libreria/flags (codice ISO a due lettere minuscole)")
    img = Image.open(f).convert("RGB")
    h = 645
    w = min(930, max(645, round(h * img.width / img.height)))
    k = max(w / img.width, h / img.height)
    img = img.resize((math.ceil(img.width * k), math.ceil(img.height * k)), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    a = np.asarray(img.crop((x, y, x + w, y + h)), np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    a = np.clip(a + (26 * np.sin((xx + yy * .27) / w * 9.5))[..., None], 0, 255)  # pieghe leggere della stoffa
    card = Image.new("RGBA", (w, h), (255, 255, 255, 255))
    b = 21
    inner = Image.new("L", (w, h), 0)
    ImageDraw.Draw(inner).rounded_rectangle((b, b, w - b, h - b), 34, fill=255)
    card.paste(Image.fromarray(a.astype(np.uint8)), (0, 0), inner)
    big = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * 2 - 1, h * 2 - 1), 100, fill=255)
    card.putalpha(big.resize((w, h), Image.LANCZOS))
    return with_shadow(card)


def icon_sprite(path):
    img = Image.open(path).convert("RGBA")
    k = 660 / max(img.size)
    return with_shadow(img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS))


def text_sprites(text, color, size, font):
    """Una immagine per ogni lettera digitata; la frase è già centrata sulla lunghezza finale."""
    size = round(size * 1.5)
    f = ImageFont.truetype(str(FONTS / font), size)
    while f.getlength(text) > 1000 * 1.5:
        size -= 4
        f = ImageFont.truetype(str(FONTS / font), size)
    W, H, out = round(f.getlength(text)) + 240, size * 2, []
    glow = np.float32(rgb(color)[::-1])
    for n in range(1, len(text) + 1):
        m = Image.new("L", (W, H), 0)
        ImageDraw.Draw(m).text((120, H / 2), text[:n], font=f, fill=255, anchor="lm")
        m = np.asarray(m, np.float32) / 255
        keep = np.ones_like(m)
        for r in (4.5, 10, 22, 42):
            keep *= 1 - np.clip(cv2.GaussianBlur(m, (0, 0), r), 0, 1)
        halo = 1 - keep
        s = np.dstack([halo[..., None] * glow, halo * 255])
        out.append(s * (1 - m[..., None]) + m[..., None] * 255)
    return out


# ---------------------------------------------------------------- Preparazione

class Fx:
    def __init__(self, name):
        self.p = p = load_plan(name)
        self.name, self.cfg = name, p["preset"].get("effects")
        self.items = p["plan"].get("effects") or []
        if not self.items or not self.cfg:
            raise StudioError("servono 'effects' in edit_plan.json e una sezione 'effects' nel preset")
        out = p["preset"]["output"]
        self.W, self.H, self.fps = out["width"], out["height"], out["fps"]
        self.K = self.W / p["design"]["output"]["width"]
        self.dur, self.tl = p["duration"], p["timeline"]
        self.n = round(self.dur * self.fps)
        self.library = {i["id"]: i for i in load_json(LIBRARY / "manifest.json")["items"]}
        self.zooms, self.flashes, self.shakes, self.dims = [], [], [], []
        self.objects, self.texts, self.snow, self.warm, self.sounds = [], [], [], [], []
        self.spans = []  # inizio e fine di ogni effetto, per timeline.py
        # Tempi di entrata e uscita: li decide lo stile, uguali per tutti gli effetti
        self.in_s, self.out_s, self.zoom_out_s = (self.cfg.get(k) for k in ("in_s", "out_s", "zoom_out_s"))
        for i, e, shift in expand_effects(self.items, self.cfg, self.tl):
            self.prepare(e, f"effects[{i}] {e['type']}", shift)

    def lib(self, key, typ, what):
        item = self.library.get(key)
        if not item or item["type"] != typ:
            raise StudioError(f"{what}: '{key}' non è un {typ} di libreria/manifest.json")
        path = LIBRARY / item["file"]
        if not path.is_file():
            raise StudioError(f"{what}: file mancante libreria/{item['file']}")
        return item, path

    def sound(self, key, t, gain, what):
        item, path = self.lib(key, "sfx", what)
        self.sounds.append((path, max(0.0, t), item.get("default_gain_db", 0) + gain))

    def segment(self, t):
        return next((s for s in reversed(self.tl) if t >= s["t0"] - 1e-6), self.tl[0])

    def panel(self, t, name):
        """Fascia del quadro (pixel del video) occupata da webcam o gioco nel layout di quel momento."""
        regions = self.p["preset"]["layouts"][self.segment(t)["layout"]]["regions"]
        r = next((r for r in regions if (r["region"] == "facecam") == (name == "cam")), regions[0])
        x, y, w, h = r["dst"]
        return x, y, w, h

    def prepare(self, e, what, shift=0.0):
        kind, t = e["type"], max(0.0, resolve_anchor(e["anchor"], self.tl, what) + shift)
        d = {**self.cfg["defaults"].get(kind, {}), **e}
        end = min(self.dur, t + effect_duration(d, "duration" in e))
        gain = d.get("gain_db", 0)
        self.spans.append((t, min(self.dur, t + {"flash": .5, "shake": .4}.get(kind, end - t))))
        if d.get("sound") and kind not in ("flags", "text"):
            self.sound(d["sound"], t + d.get("sound_offset_s", 0), gain, what)
        if kind == "zoom":
            cut = end >= self.dur - .05 or any(abs(s["t0"] - end) < .05 for s in self.tl)
            self.zooms.append((t, end, d["amount"], d["attack_s"], 0 if cut else self.zoom_out_s or .22))
        elif kind == "flash":
            self.flashes.append((t, rgb(self.color(d["color"])), d["strength"]))
        elif kind == "shake":
            self.shakes.append((t, d["amount"]))
        elif kind == "snow":
            self.snow.append((t, end, icon_sprite(self.lib(d["library_id"], "overlay", what)[1])))
        elif kind == "warm":
            self.warm.append((t, end, d["strength"]))
        elif kind == "text":
            if not d.get("text"):
                raise StudioError(f"{what}: manca 'text'")
            pics = text_sprites(d["text"], self.color(d["color"]), d["size"], self.cfg["font"])
            self.texts.append((t, end, pics, d["panel"], d["x"], d["y"], d["letter_s"]))
            if d.get("sound"):
                for k in range(len(d["text"])):
                    if d["text"][k] != " ":
                        self.sound(d["sound"], t + k * d["letter_s"], gain - (k % 3), what)
        elif kind == "flag":
            self.objects.append(dict(a=t, b=end, spr=flag_sprite(d["code"]), panel=d["panel"], x=d["x"], y=d["y"], s=d["scale"], into=None, out=None))
        elif kind == "flags":
            codes, delays = d["codes"], d.get("delays") or [.35 * i for i in range(len(d["codes"]))]
            if len(delays) != len(codes):
                raise StudioError(f"{what}: 'delays' deve avere un valore per bandiera")
            for i, (c, q) in enumerate(zip(codes, delays)):
                if t + q >= end:
                    raise StudioError(f"{what}: la bandiera '{c}' arriverebbe dopo la fine dell'effetto")
                x = .5 + (i - (len(codes) - 1) / 2) * min(.6 * d["scale"], .9 / len(codes))
                self.objects.append(dict(a=t + q, b=end, spr=flag_sprite(c), panel=d["panel"], x=x, y=d["y"], s=d["scale"] * min(1, 3 / len(codes)), into=None, out=(0, -1)))
                if d.get("sound"):
                    self.sound(d["sound"], t + q, gain, what)
        elif kind == "icon":
            spr = icon_sprite(self.lib(d.get("library_id", ""), "overlay", what)[1])
            self.objects.append(dict(a=t, b=end, spr=spr, panel=d["panel"], x=d["x"], y=d["y"], s=d["scale"], into=DIRS[d["from"]], out=DIRS[d.get("to", d["from"])]))
        if d.get("dim"):
            self.dims.append((t, end, d["panel"]))

    def drift(self, t):
        return self.cfg.get("cam_drift", 0)

    def color(self, c):
        return self.cfg["colors"].get(c, c)

    # ------------------------------------------------------------ Disegno

    def paste(self, f, spr, x, y, sc, ang=0.0, alpha=1.0):
        """Immagine premoltiplicata centrata in x,y (pixel del video)."""
        h, w = spr.shape[:2]
        s = sc * self.K / 1.5
        if s < .01 or alpha <= 0:
            return
        c, n = math.cos(ang) * s, math.sin(ang) * s
        bw, bh = abs(w * c) + abs(h * n), abs(w * n) + abs(h * c)
        x0, y0 = max(0, int(x - bw / 2)), max(0, int(y - bh / 2))
        x1, y1 = min(self.W, int(x + bw / 2) + 1), min(self.H, int(y + bh / 2) + 1)
        if x1 - x0 < 2 or y1 - y0 < 2:
            return
        if s < .5:  # warpAffine non media i pixel: si dimezza prima, altrimenti sfarfalla
            spr = cv2.resize(spr, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
            c, n, h, w = c * w / (w // 2), n * h / (h // 2), h // 2, w // 2
        M = np.float32([[c, -n, x - x0 - c * w / 2 + n * h / 2], [n, c, y - y0 - n * w / 2 - c * h / 2]])
        q = cv2.warpAffine(spr, M, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR) * alpha
        r = f[y0:y1, x0:x1].astype(np.float32)
        f[y0:y1, x0:x1] = np.clip(r * (1 - q[..., 3:] / 255) + q[..., :3], 0, 255).astype(np.uint8)

    def spot(self, t, panel, x, y):
        px, py, w, h = self.panel(t, panel)
        return px + x * w, py + y * h

    def pose(self, o, t):
        out = self.out_s or .24
        e, q = back((t - o["a"]) / (self.in_s or (.34 if o["into"] else .26))), max(0.0, (t - o["b"] + out) / out) ** 2
        x, y = self.spot(o["a"], o["panel"], o["x"], o["y"])
        sway, s = .045 * math.sin((t - o["a"]) * 5), o["s"]
        if o["into"]:
            x += o["into"][0] * (1 - e) * .88 * self.W
            y += o["into"][1] * (1 - e) * .47 * self.H
            s *= .8 + .2 * e
            sway -= (1 - e) * .7
        else:
            s *= max(0.0, e)
        if o["out"]:
            x += o["out"][0] * q * 1.02 * self.W
            y += o["out"][1] * q * .52 * self.H
            sway += q * .5 * (o["into"] is not None)
        else:
            s *= 1 - q
        return x, y, s, sway

    def busy(self):
        """Tratti [da, a) in fotogrammi in cui c'è qualcosa da disegnare: gli altri non passano da Python."""
        if self.cfg.get("cam_drift"):
            return [(0, self.n)]
        spans = ([z[:2] for z in self.zooms + self.dims + self.warm + self.snow + self.texts] + [(o["a"], o["b"]) for o in self.objects]
                 + [(f[0], f[0] + .5) for f in self.flashes] + [(s[0], s[0] + .4) for s in self.shakes])
        out = []
        for a, b in sorted((max(0, int(a * self.fps) - 1), min(self.n, int(b * self.fps) + 2)) for a, b in spans):
            if out and a <= out[-1][1] + 15:
                out[-1][1] = max(b, out[-1][1])
            elif b > a:
                out.append([a, b])
        return out

    def frame(self, f, i):
        t, f, W, H = i / self.fps, f.copy(), self.W, self.H
        x0, y0, w, h = self.panel(t, "cam")
        drift = self.drift(t)
        z = 1 + drift * (2 + math.sin(t * .9))
        for a, b, k, att, rel_s in self.zooms:
            if a <= t < b:
                z = max(z, 1 + (k - 1) * min(ease((t - a) / att), ease((b - t) / rel_s) if rel_s else 1))
        c = f[y0:y0 + h, x0:x0 + w]
        cx, cy = w * .46 + 800 * drift * math.sin(t * .7), h * .46 + 600 * drift * math.sin(t * .53)
        if z != 1 or drift:
            c[:] = cv2.warpAffine(c, np.float32([[z, 0, cx * (1 - z)], [0, z, cy * (1 - z)]]), (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        for a, b, name in self.dims:
            if a <= t < b:
                m = min(ease((t - a) / (self.in_s or .22)), ease((b - t) / (self.out_s or .22)))
                px, py, pw, ph = self.panel(t, name)
                r = f[py:py + ph, px:px + pw]
                s = cv2.GaussianBlur(cv2.resize(r, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA), (0, 0), 1 + 5 * m)
                r[:] = cv2.addWeighted(r, 1 - m, cv2.resize(s, (pw, ph)), m * .55, 0)
        for a, b, k in self.warm:
            if a <= t < b:
                m = min(ease((t - a) / .4), ease((b - t) / .3)) * k
                f = cv2.addWeighted(f, 1 - m * .5, np.full_like(f, (30, 150, 255)), m, 0)
        for o in self.objects:
            if not o["a"] <= t < o["b"]:
                continue
            p0, p1 = self.pose(o, t), self.pose(o, t + .5 / self.fps)
            v = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) + abs(p1[3] - p0[3]) * 240
            if v < 7:
                self.paste(f, o["spr"], *p0)
                continue
            n, acc = min(17, 5 + int(v / 9)), np.zeros(f.shape, np.float32)  # scia di movimento
            for k in range(n):
                g = f.copy()
                self.paste(g, o["spr"], *self.pose(o, max(o["a"], t + (k / (n - 1) - .5) / self.fps * 1.3)))
                acc += g
            f = (acc / n).astype(np.uint8)
        for a, b, spr in self.snow:
            if a <= t < b:
                m = min(ease((t - a) / .25), ease((b - t) / .4))
                for k in range(26):
                    r = np.random.default_rng(k).random(5)
                    y = -.08 + (r[0] * 1.2 + (t - a) * (.26 + .26 * r[1])) % 1.17
                    self.paste(f, spr, W * ((k * .618) % 1) + .04 * W * math.sin(t * 2 + k), y * H, .12 + .22 * r[2], t * (r[3] - .5) * 4 + k, m * (.55 + .45 * r[4]))
        for a, b, pics, panel, x, y, dt in self.texts:
            if a <= t < b:
                n, out, done = len(pics), ease((b - t) / (self.out_s or .16)), a + len(pics) * dt
                s = 1 + (.10 * math.exp(-(t - done) * 14) if t > done else 0) + .012 * math.sin(t * 7)
                px, py = self.spot(a, panel, x, y)
                self.paste(f, pics[min(n, 1 + int((t - a) / dt)) - 1], px, py, s * (.7 + .3 * out), 0, out * (.93 + .07 * math.sin(t * 40)))
        for a, col, k in self.flashes:
            if a <= t < a + .5:
                m = k * (1 - (t - a) / .5) ** 1.6 * min(1, (t - a + .017) / .033)
                f = cv2.addWeighted(f, 1 - m * .6, np.full_like(f, col[::-1]), m, 0)
        for a, k in self.shakes:
            if a <= t < a + .4:
                q = k * self.K * (1 - (t - a) / .4) ** 2
                f = cv2.warpAffine(f, np.float32([[1.03, 0, -W * .015 + q * math.sin(t * 90)], [0, 1.03, -H * .015 + q * math.cos(t * 77)]]), (W, H), borderMode=cv2.BORDER_REPLICATE)
        return f

    # ------------------------------------------------------------ Uscita

    @property
    def clean(self):
        f = work_dir(self.name) / "capcut_kit" / "clean.mp4"
        if not f.is_file():
            raise StudioError(f"manca {rel(f)}: lancia prima render.py")
        return f

    def reader(self, ss=0.0, n=None):
        return subprocess.Popen([tool("ffmpeg"), "-v", "error", *gpu_decode(), "-ss", f"{ss:.4f}", "-i", str(self.clean), *(["-frames:v", str(n)] if n else []),
                                 "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, bufsize=self.W * self.H * 3)

    def read(self, proc):
        b = proc.stdout.read(self.W * self.H * 3)
        return np.frombuffer(b, np.uint8).reshape(self.H, self.W, 3) if len(b) == self.W * self.H * 3 else None

    def mix_sounds(self, path):
        n = round(self.dur * 48000)
        x = np.zeros(n)
        for f, t, db in self.sounds:
            with wave.open(str(f)) as h:
                if (h.getnchannels(), h.getframerate(), h.getsampwidth()) != (1, 48000, 2):
                    raise StudioError(f"{rel(f)}: serve un WAV mono 48 kHz 16 bit")
                s = np.frombuffer(h.readframes(h.getnframes()), "<i2") / 32768
            i = round(t * 48000)
            s = s[:max(0, n - i)]
            x[i:i + len(s)] += s * 10 ** (db / 20)
        with wave.open(str(path), "wb") as h:
            h.setnchannels(1)
            h.setsampwidth(2)
            h.setframerate(48000)
            h.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())

    def photos(self, times):
        def one(t):
            i = round(t * self.fps)
            proc = self.reader(i / self.fps, 1)
            f = self.read(proc)
            proc.wait()
            if f is None:
                raise StudioError(f"nessun fotogramma a {t}s")
            g = cv2.resize(self.frame(f, i), (360, round(360 * self.H / self.W)), interpolation=cv2.INTER_AREA)
            cv2.putText(g, f"{t:g}", (6, 24), 0, .8, (0, 255, 255), 2)
            return g
        with ThreadPoolExecutor(6) as pool:
            pics = list(pool.map(one, times))
        cols = min(7, len(pics))
        pics += [np.zeros_like(pics[0])] * (-len(pics) % cols)
        out = project_dir(self.name) / "look" / "effetti.png"
        out.parent.mkdir(exist_ok=True)
        cv2.imencode(".png", np.vstack([np.hstack(pics[k:k + cols]) for k in range(0, len(pics), cols)]))[1].tofile(str(out))
        return out

    def render(self):
        build, out = subs.build(self.name, self.p), final_video(self.name)
        out.parent.mkdir(parents=True, exist_ok=True)
        kit = work_dir(self.name) / "capcut_kit"
        self.mix_sounds(kit / "effetti.wav")
        if abs(probe(self.clean)["video_duration"] - self.dur) > 1.5 / self.fps:
            raise StudioError("il video di base non corrisponde al piano: rilancia render.py")
        busy, limit = self.busy(), 10 ** ((self.p["preset"]["audio"]["limit_db"] - .6) / 20)

        # Dalla pipe arrivano solo i tratti con effetti: setpts li rimette al loro secondo sopra il video intero
        pts, seen, end = "N", 0, 0
        for a, b in busy:
            pts += f"+gte(N,{seen})*{a - end}"
            seen, end = seen + b - a, b
        on = "+".join(f"between(n,{a},{b - 1})" for a, b in busy)
        fonts = os.path.relpath(FONTS, build).replace("\\", "/")
        dst = subprocess.Popen(
            [tool("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{self.W}x{self.H}", "-r", str(self.fps), "-i", "-",
             *gpu_decode(), "-i", str(self.clean), "-i", str(kit / "effetti.wav"), "-filter_complex",
             f"[0:v]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setpts='round(({pts})/{self.fps}/TB)'[fxv];"
             f"[1:v]setpts=round(N/{self.fps}/TB),format=yuv420p[base];[base][fxv]overlay=eof_action=pass:repeatlast=0:enable='{on}',format=yuv420p,ass=subs.ass:fontsdir={fonts}[v];"
             f"[2:a]aformat=channel_layouts=stereo[fx];[1:a][fx]amix=inputs=2:normalize=0:duration=first,alimiter=limit={limit:.4f}:level=false:latency=true,aresample=48000[a]",
             "-map", "[v]", "-map", "[a]", *encoder_args(), "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE, cwd=build)
        with ThreadPoolExecutor(8) as pool:
            queue, done = deque(), 0
            for a, b in busy:
                src = self.reader(max(0, a / self.fps - .002), b - a)
                for i in range(a, b):
                    f = self.read(src)
                    if f is None:
                        break
                    queue.append(pool.submit(self.frame, f, i))
                    done += 1
                    if len(queue) > 16:
                        dst.stdin.write(queue.popleft().result().data)
                src.stdout.close()
                src.wait()
            while queue:
                dst.stdin.write(queue.popleft().result().data)
        dst.stdin.close()
        if dst.wait() or done != seen:
            raise StudioError(f"effetti incompleti: {done} fotogrammi su {seen}. Se il piano è cambiato, rilancia render.py")
        return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--photos")
    a = ap.parse_args()
    cv2.setNumThreads(1)
    t, fx = time.time(), Fx(a.project)
    if a.photos:
        print(rel(fx.photos([float(x) for x in a.photos.split(",")])))
        return
    print(f"Effetti: {len(fx.items)}, suoni: {len(fx.sounds)}")
    out = fx.render()
    print(f"Render effetti in {time.time() - t:.1f}s -> {rel(out)}")


if __name__ == "__main__":
    cli(main)
