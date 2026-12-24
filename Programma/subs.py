"""Stadio 3a: sottotitoli .srt (puliti, per CapCut) e .ass (parola corrente evidenziata).

  python Programma/subs.py NOME        (render.py lo esegue già da solo)
"""
import argparse
import re

from common import StudioError, cli, load_json, load_plan, project_dir, rel, save_json, work_dir
from titles import cards, events as title_events


def norm(w):
    return re.sub(r"[^\w']+", "", w.lower())


def timeline_words(p, transcript):
    """Riporta ogni parola dal tempo sorgente al tempo del montaggio."""
    opts = p["plan"].get("subtitles", {})
    repl = {norm(k): v for k, v in opts.get("replacements", {}).items()}
    edits, out = opts.get("word_edits", {}), []
    scene, before = None, None  # stessa scena: pezzi divisi solo per togliere un "ehm" o una pausa
    for s in p["timeline"]:
        if not (before and before["source"] == s["source"] and before["layout"] == s["layout"]
                and -.05 < s["start"] - before["start"] - before["src_len"] < 2.5):
            scene = s["id"]
        before = s
        if not s.get("captions", True):
            continue
        for w in transcript.get(s["source"], {}).get("words", []):
            if not s["start"] <= (w["start"] + w["end"]) / 2 < s["start"] + s["src_len"]:
                continue
            text = w["word"]
            if norm(text) in repl:
                tail = re.search(r"[.,!?…;:]*$", text).group()
                text = repl[norm(text)] + tail
            text = edits.get(f"{s['source']}:{w['i']}", text).strip()
            t = [min(max(0.0, (x - s["start"]) / s["speed"]), s["duration"]) + s["t0"] for x in (w["start"], w["end"])]
            out.append({"text": text, "raw": w["word"], "start": t[0], "end": t[1], "segment": s["id"], "scene": scene, "layout": s["layout"],
                        "seg_end": s["t0"] + s["duration"]})
    return out


CLAUSE = set("che perché quindi e ma però se prima quando dove per con di in più come così o non".split())

HANGING = CLAUSE | set("il lo la i gli le l un uno una a da su tra fra del dello della dei degli delle al alla ai agli alle dal dalla nel nella sul sulla mi ti si ci vi".split())


def continues(a, b, st):
    """La frase prosegue: stesso pezzo, oppure un taglio che ha solo tolto un "ehm" o una pausa a metà frase."""
    if a["segment"] == b["segment"]:
        return True
    return bool(st.get("balance")) and a["scene"] == b["scene"] and a["text"][-1] not in ".,;:!?…" and (
        b["raw"].strip()[:1].islower() or norm(a["text"]) in HANGING)


def rebalance(groups, st):
    """Una frase troppo lunga non lascia una o due parole da sole nel blocco dopo: si ridivide a metà, meglio dove cambia il senso."""
    length = lambda ws: len(" ".join(w["text"] for w in ws))
    for a, b in zip(groups, groups[1:]):
        if (len(b) > 2 or not continues(a[-1], b[0], st) or a[-1]["text"][-1] in ".!?…"
                or b[0]["start"] - a[-1]["end"] > st["max_gap_s"]):
            continue
        ws, best = a + b, None
        for k in range(2, len(ws) - 1):
            left, right = ws[:k], ws[k:]
            if any(len(g) > st["max_words"] or length(g) > st["max_chars"] for g in (left, right)):
                continue
            score = abs(length(left) - length(right)) - (12 if norm(right[0]["text"]) in CLAUSE else 0) \
                + (12 if re.fullmatch(r"[\w']{1,3}", left[-1]["text"]) else 0)
            if best is None or score < best[0]:
                best = (score, k)
        if best:
            a[:], b[:] = ws[:best[1]], ws[best[1]:]


def group(words, st):
    joined = []
    for w in (w for w in words if w["text"]):  # Whisper separa "l" e "'ho": si riuniscono
        if joined and w["text"][0] in "'’" and continues(joined[-1], w, st):
            joined[-1] = {**joined[-1], "text": joined[-1]["text"] + w["text"], "end": w["end"], "seg_end": w["seg_end"]}
        else:
            joined.append(w)
    groups = []
    for w in joined:
        g = groups[-1] if groups else None
        if (not g or not continues(g[-1], w, st) or w["start"] - g[-1]["end"] > st["max_gap_s"]
                or len(g) >= st["max_words"] or len(" ".join(x["text"] for x in [*g, w])) > st["max_chars"]
                or g[-1]["text"][-1] in ".!?…"):
            # Una parola breve ("di", "una") non chiude la riga: passa a quella dopo.
            weak = (g and len(g) > 1 and continues(g[-1], w, st) and re.fullmatch(r"[\w']{1,3}", g[-1]["text"])
                    and w["start"] - g[-1]["end"] <= st["max_gap_s"])
            groups.append([g.pop(), w] if weak else [w])
        else:
            g.append(w)
    if st.get("balance"):
        rebalance(groups, st)
    spans = []
    for i, g in enumerate(groups):
        # Resta a schermo ancora un attimo, senza invadere il gruppo o il segmento successivo.
        limit = min(g[-1]["seg_end"], groups[i + 1][0]["start"] if i + 1 < len(groups) else 1e9)
        end = min(max(g[-1]["end"] + st.get("hold_s", 0.15), g[0]["start"] + 0.4), max(limit, g[-1]["end"]))
        if st.get("strip_punctuation"):  # la punteggiatura ha già deciso dove spezzare: a schermo restano solo ? e !
            g = [{**w, "text": re.sub(r"(?<=.)[.,;:]+$", "", w["text"])} for w in g]
        spans.append((g, g[0]["start"], end))
    return spans


def stamp(t, sep, digits):
    unit = 10 ** digits
    n = round(t * unit)
    s, f = divmod(n, unit)
    h = f"{s // 3600:02d}" if digits == 3 else f"{s // 3600}"
    return f"{h}:{s // 60 % 60:02d}:{s % 60:02d}{sep}{f:0{digits}d}"


def srt(spans):
    return "\n".join(f"{i}\n{stamp(a, ',', 3)} --> {stamp(b, ',', 3)}\n{' '.join(w['text'] for w in g)}\n"
                     for i, (g, a, b) in enumerate(spans, 1))


def color(hexa):
    return f"&H00{hexa[5:7]}{hexa[3:5]}{hexa[1:3]}".upper()


def clean_text(s):
    return s.replace("\\", "/").replace("{", "(").replace("}", ")")


def title_style(p):
    t = p["preset"].get("titles")
    if not t:
        if any(s.get("title") for s in p["timeline"]):
            raise StudioError(f"il preset '{p['plan']['preset']}' non definisce lo stile 'titles'")
        return []
    return [f"Style: Title,{t['font']},{t['size']},{color(t['color'])},{color(t['color'])},&H00000000,&H00000000,"
            "0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1"]


def card_style(p):
    c = p["preset"].get("cards")
    if not c:
        if any(s.get("cards") for s in p["timeline"]):
            raise StudioError(f"il preset '{p['plan']['preset']}' non definisce lo stile 'cards'")
        return []
    return [f"Style: Card,{c['font']},{c['size']},{color(c['color'])},{color(c['color'])},&H00000000,&H80000000,"
            f"0,{-1 if c['italic'] else 0},0,0,100,100,0,0,1,{c['outline']},{c['shadow']},5,0,0,0,1"]


def ass(spans, p):
    # Si scrive nei pixel del preset (PlayRes): libass riscala tutto alla risoluzione del video.
    p = {**p, "preset": p["design"]}
    st, out = p["preset"]["subtitles"], p["preset"]["output"]
    keys = {norm(k) for k in p["plan"].get("subtitles", {}).get("keywords", [])}
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {out['width']}", f"PlayResY: {out['height']}",
        "WrapStyle: 0", "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, "
        "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Main,{st['font']},{st['size']},{color(st['color'])},{color(st['color'])},&H00000000,&H80000000,0,0,0,0,"
        f"100,100,0,0,1,{st['outline']},{st['shadow']},5,60,60,0,1",
        *title_style(p),
        *card_style(p),
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    titled = [s for s in p["timeline"] if s.get("title")]
    for i, s in enumerate(titled, 1):
        t = p["preset"]["titles"]
        lines += title_events(i, clean_text(s["title"]).upper(), s["t0"], min(p["duration"], s["t0"] + t["seconds"]), out["fps"], t, stamp, color)
    for s in p["timeline"]:
        if s.get("cards"):
            lines += cards(s, p["preset"]["cards"], out, out["fps"], stamp, clean_text)
    for g, a, b in spans:
        y = p["preset"]["layouts"][g[0]["layout"]]["subtitle_y"]
        rows = [[]]  # con line_chars le righe si spezzano qui, per avere un'interlinea più stretta di quella del font
        for j, w in enumerate(g):
            if rows[-1] and len(" ".join(g[k]["text"] for k in [*rows[-1], j])) > st.get("line_chars", 1e9):
                rows.append([])
            rows[-1].append(j)
        for i in range(len(g)):
            t0 = a if i == 0 else g[i]["start"]
            t1 = b if i == len(g) - 1 else g[i + 1]["start"]
            if round(t1 * 100) <= round(t0 * 100):
                continue
            text = []
            for j, w in enumerate(g):
                s = w["text"].upper() if st["uppercase"] else w["text"]
                s = clean_text(s)
                c = st["active_color"] if j == i else st["keyword_color"] if norm(w["text"]) in keys else None
                text.append(f"{{\\c{color(c)}&}}{s}{{\\r}}" if c else s)
            for n, row in enumerate(rows):
                ry = round(y + (n - (len(rows) - 1) / 2) * st.get("line_height", 0))
                lines.append(f"Dialogue: 0,{stamp(t0, '.', 2)},{stamp(t1, '.', 2)},Main,,0,0,0,,"
                             f"{{\\an5\\pos({out['width'] // 2},{ry})}}{' '.join(text[j] for j in row)}")
    return "\n".join(lines) + "\n"


def build(name, p):
    """Scrive .ass, .srt e timeline.json; restituisce la cartella di lavoro."""
    pdir = project_dir(name)
    words = timeline_words(p, load_json(pdir / "analysis" / "transcript.json")["sources"])
    spans, folder = group(words, p["preset"]["subtitles"]), work_dir(name) / "build"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "subs.ass").write_text(ass(spans, p), encoding="utf-8")
    kit = work_dir(name) / "capcut_kit"
    kit.mkdir(parents=True, exist_ok=True)
    (kit / "subs.srt").write_text(srt(spans), encoding="utf-8")
    save_json(folder / "timeline.json", {
        "duration": p["duration"], "words": [{k: w[k] for k in ("raw", "text", "start", "end")} for w in words],
        "segments": [{k: s[k] for k in ("id", "source", "start", "duration", "t0", "layout")} for s in p["timeline"]]})
    print(f"Sottotitoli: {len(spans)} blocchi, {len(words)} parole -> {rel(kit / 'subs.srt')}")
    return folder


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    a = ap.parse_args()
    build(a.project, load_plan(a.project))


if __name__ == "__main__":
    cli(main)
