"""Targhetta animata con numero e nome della clip, disegnata in ASS (stile e colori: "titles" nel preset).

Ogni fotogramma dell'animazione è un evento a sé: i tag di ASS non permettono movimenti con accelerazione.
"""
import struct
from functools import lru_cache

from common import FONTS

IN, OUT = 26, 16  # fotogrammi di entrata e uscita, a 60 fps


@lru_cache
def font_tables(file):
    d = (FONTS / file).read_bytes()
    tab = {d[12 + 16 * i:16 + 16 * i].decode(): struct.unpack(">I", d[20 + 16 * i:24 + 16 * i])[0]
           for i in range(struct.unpack(">H", d[4:6])[0])}
    u16 = lambda o: struct.unpack(">H", d[o:o + 2])[0]
    cmap = {}
    for i in range(u16(tab["cmap"] + 2)):
        o = tab["cmap"] + struct.unpack(">I", d[tab["cmap"] + 8 + 8 * i:tab["cmap"] + 12 + 8 * i])[0]
        if u16(o) != 4:
            continue
        n = u16(o + 6) // 2
        for k in range(n):
            end, start = u16(o + 14 + 2 * k), u16(o + 16 + 2 * n + 2 * k)
            delta, ro = u16(o + 16 + 4 * n + 2 * k), o + 16 + 6 * n + 2 * k
            for c in range(start, min(end, 0xFFFE) + 1):
                g = u16(ro + u16(ro) + 2 * (c - start)) if u16(ro) else c
                cmap[c] = (g + delta) & 0xFFFF if g else 0
        break
    count = u16(tab["hhea"] + 34)
    adv = [u16(tab["hmtx"] + 4 * i) for i in range(count)]
    return cmap, adv, u16(tab["OS/2"] + 74) + u16(tab["OS/2"] + 76)  # altezza "win": è la dimensione usata da libass


def text_width(text, size, file="Montserrat-ExtraBold.ttf"):
    cmap, adv, height = font_tables(file)
    return sum(adv[min(cmap.get(ord(c), 0), len(adv) - 1)] for c in text) * size / height


def cards(s, cfg, out, fps, stamp, clean):
    """Frasi al centro dello schermo, una alla volta; "typewriter" le scrive lettera per lettera."""
    lines, at = [], lambda t: stamp(max(0, s["t0"] + t - 0.5 / fps), ".", 2)
    for c in s.get("cards", []):
        rows = [clean(r) for r in c["text"].split("\n")]
        gap, total, end = cfg["size"] * cfg["line_height"], sum(map(len, rows)), min(c["end"], s["duration"])
        done = 0
        for k, row in enumerate(rows):
            y = out["height"] / 2 + (k - (len(rows) - 1) / 2) * gap
            step = cfg["type_s"] if c.get("typewriter") else 0
            first = c["start"] + step * done
            # senza macchina da scrivere c'è un solo passo: la riga intera
            steps = range(1, len(row) + 1) if step else [len(row)]
            for n in steps:
                a = first + step * (n - 1)
                b = first + step * n if step and n < len(row) else end
                if row[:n].strip():
                    lines.append(f"Dialogue: 4,{at(a)},{at(b)},Card,,0,0,0,,{{\\an5\\pos({out['width'] / 2:g},{y:.1f})}}{row[:n]}")
            done += len(row)
    return lines


def ease_out(x):
    return 1 - (1 - min(1, max(0, x))) ** 4


def ease_in(x):
    return min(1, max(0, x)) ** 3


def events(number, text, t0, end, fps, cfg, stamp, color):
    """Righe Dialogue della targhetta fra t0 e end."""
    y, h, k, size = cfg["y"], cfg["height"], cfg["slant"], cfg["size"]
    lean, gap, pad = k * h, 10, 34
    num_w = cfg["number_width"] if cfg["number"] else 0
    plate_x = num_w + (gap if num_w else 0)
    plate_w = text_width(text, size) + 2 * pad + (60 if not num_w else 0)
    tail = 16

    def quad(x0, x1):  # parallelogramma: in alto è spostato a destra
        # fuori dal bordo sinistro si taglia a x=0
        return (f"m {max(0, x0 + lean):.1f} {y} l {x1 + lean:.1f} {y} {max(0, x1):.1f} {y + h} {max(0, x0):.1f} {y + h}")

    def frame(num, plate, slide):
        """num, plate: quanto è aperto ogni pezzo (0-1); slide: rientro del testo."""
        out = []
        shape = lambda layer, c, path: out.append((layer, f"{{\\an7\\pos(0,0)\\bord0\\shad0\\1c{color(c)}&\\p1}}{path}{{\\p0}}"))
        front = plate_x + plate_w * plate
        if plate > 0.01:
            shape(2, cfg["plate_color"], quad(plate_x, front))
            shape(2, cfg["accent_color"], quad(front + gap, front + gap + tail * min(1, plate * 2)))
            out.append((3, f"{{\\an4\\pos({front - plate_w + pad + (0 if num_w else 60) + lean / 2 - 70 * slide:.1f},{y + h / 2:.1f})\\fs{size}"
                           f"\\1c{color(cfg['color'])}&\\fax{-k}\\clip({quad(plate_x, front)})}}{text}"))
        if num_w and num > 0.01:
            edge = num_w * num
            shape(2, cfg["accent_color"], f"m 0 {y} l {edge + lean:.1f} {y} {edge:.1f} {y + h} 0 {y + h}")
            out.append((3, f"{{\\an5\\pos({edge - num_w / 2 + lean / 2 + 4:.1f},{y + h / 2:.1f})\\fs{size}\\1c{color(cfg['number_color'])}&"
                           f"\\fax{-k}}}{number:02d}"))
        return out

    n0, n1 = round(t0 * fps), round(end * fps)
    a, b = round(IN * fps / 60), round(OUT * fps / 60)
    at = lambda n: stamp(max(0, (n - 0.5) / fps), ".", 2)  # confine a metà fra due fotogrammi
    lines = []

    def emit(n, m, parts):
        lines.extend(f"Dialogue: {layer},{at(n)},{at(m)},Title,,0,0,0,,{body}" for layer, body in parts)

    for i in range(a):
        f = i / a
        emit(n0 + i, n0 + i + 1, frame(ease_out((f + 1 / a) / 0.55), ease_out((f - 0.12) / 0.8), 1 - ease_out((f - 0.2) / 0.8)))
    emit(n0 + a, n1 - b, frame(1, 1, 0))
    for i in range(b):
        f = (i + 1) / b
        emit(n1 - b + i, n1 - b + i + 1, frame(1 - ease_in((f - 0.35) / 0.65), 1 - ease_in(f / 0.75), 0))
    return lines
