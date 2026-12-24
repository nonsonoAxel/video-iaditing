"""Stadio 1: trascrizione a livello di parola e metriche audio/scene.

  python Programma/analyze.py NOME [--model large-v3-turbo] [--language it] [--extract-frames 12.5,48]
"""
import argparse
import ctypes
import os
import re
import sys
import sysconfig
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from common import VIDEO_EXT, StudioError, cli, ffmpeg, probe, project_dir, rel, save_json


def cuda_ready():
    """Precarica le DLL: se mancano, CTranslate2 può chiudere il processo senza eccezioni."""
    if os.name == "nt":
        base = Path(sysconfig.get_paths()["purelib"]) / "nvidia"
        for d in base.glob("*/bin"):
            os.add_dll_directory(str(d))
            os.environ["PATH"] = f"{d}{os.pathsep}{os.environ['PATH']}"
        for dll in ("cublas64_12.dll", "cudnn64_9.dll", "cudnn_ops64_9.dll"):
            try:
                ctypes.WinDLL(dll)
            except OSError:
                print(f"AVVISO: {dll} non caricabile, uso la CPU.", file=sys.stderr)
                return False
    import ctranslate2
    if ctranslate2.get_cuda_device_count() == 0:
        print("AVVISO: nessuna GPU CUDA, uso la CPU.", file=sys.stderr)
        return False
    return True


def extract_wav(video, wav):
    """WAV allineato allo zero del contenitore: PyAV ignorerebbe un audio che parte in ritardo."""
    Path(wav).parent.mkdir(parents=True, exist_ok=True)
    ffmpeg(["-i", video, "-vn", "-af", "aresample=16000:async=1:min_hard_comp=0.01:first_pts=0", "-ac", "1", "-c:a", "pcm_s16le", wav])


def read_wav(wav):
    with wave.open(str(wav)) as f:
        return np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).astype(np.float32) / 32768


def tighten(words, x, hop=.02, below_db=22, pause_s=.14):
    """Whisper allunga le parole sopra le pause: la parola resta solo sul tratto di voce più lungo tra quelli che copre."""
    n = int(16000 * hop)
    db = 20 * np.log10(np.sqrt((x[:len(x) // n * n].reshape(-1, n) ** 2).mean(1)) + 1e-6)
    if not len(db):
        return words
    loud = db > np.percentile(db[db > -60], 90) - below_db if (db > -60).any() else db > 0
    for w in words:
        a, b = round(w["start"] / hop), round(w["end"] / hop)
        on = [i for i in range(a, min(b, len(loud))) if loud[i]]
        if not on:
            continue
        runs = [[on[0], on[0] + 1]]
        for i in on[1:]:
            if (i - runs[-1][1]) * hop >= pause_s:
                runs.append([i, i + 1])
            runs[-1][1] = i + 1
        i, j = max(runs, key=lambda r: r[1] - r[0])
        least = .04 + .035 * len(w["word"].strip(" .,;:!?…"))  # più corta di così non si può dire
        if (b - j) * hop >= pause_s:
            w["end"] = round(min(w["end"], max(j * hop, w["start"] + least)), 3)
        if (i - a) * hop >= pause_s:
            w["start"] = round(max(w["start"], min(i * hop, w["end"] - least)), 3)
    return words


def transcribe(wavs, model_name="large-v3-turbo", language=None):
    """[(id, wav)] -> {id: trascrizione}. CUDA float16, altrimenti CPU int8."""
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    from faster_whisper import WhisperModel

    def run(device, compute):
        model, out = WhisperModel(model_name, device=device, compute_type=compute), {}
        for sid, wav in wavs:
            # Array e non percorso: faster-whisper 1.2.1 non sa aprire file con PyAV 19
            segs, info = model.transcribe(read_wav(wav), word_timestamps=True, vad_filter=True, language=language,
                                          condition_on_previous_text=False)
            words, sentences = [], []
            for s in segs:
                sentences.append({"start": round(s.start, 3), "end": round(s.end, 3), "text": s.text.strip()})
                for w in s.words or []:
                    words.append({"i": len(words), "start": round(float(w.start), 3), "end": round(float(w.end), 3),
                                  "word": w.word.strip(), "p": round(float(w.probability), 2)})
            out[sid] = {"language": info.language, "device": f"{device}/{compute}", "sentences": sentences, "words": tighten(words, read_wav(wav))}
        return out

    if cuda_ready():
        try:
            return run("cuda", "float16")
        except (RuntimeError, ValueError) as e:
            print(f"AVVISO: CUDA fallita ({e}), riprovo su CPU.", file=sys.stderr)
    return run("cpu", "int8")


def audio_metrics(wav):
    x = read_wav(wav)
    hop = 1600  # 0,1 s
    if len(x) < hop:
        return {"levels_db": [], "peaks": [], "silences": []}
    n = len(x) // hop
    db = 20 * np.log10(np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(axis=1)) + 1e-6)
    audible = db[db > -60]
    speech = float(np.median(audible)) if len(audible) else -60.0

    # Picchi: massimi locali ben sopra il livello tipico, distanziati di almeno 1 s.
    peaks = []
    for i in sorted(range(n), key=lambda i: -db[i]):
        if db[i] < speech + 6 or len(peaks) >= 40:
            break
        if all(abs(i - p) >= 10 for p in peaks):
            peaks.append(i)

    threshold = round(max(-55.0, speech - 18), 1)
    log = ffmpeg(["-i", wav, "-af", f"silencedetect=noise={threshold}dB:d=0.3", "-f", "null", "-"], loglevel="info").stderr
    starts = [max(0.0, float(v)) for v in re.findall(r"silence_start: (-?[\d.]+)", log)]
    ends = [float(v) for v in re.findall(r"silence_end: ([\d.]+)", log)] + [len(x) / 16000]
    half = db[:n // 5 * 5].reshape(-1, 5).max(axis=1)
    return {"typical_db": round(speech, 1), "silence_threshold_db": threshold,
            "silences": [{"start": round(s, 2), "end": round(e, 2)} for s, e in zip(starts, ends)],
            "peaks": [{"t": round(i / 10, 1), "db": round(float(db[i]), 1)} for i in sorted(peaks)],
            "levels_step_s": 0.5, "levels_db": [round(float(v), 1) for v in half]}


def scene_changes(video):
    log = ffmpeg(["-i", video, "-an", "-vf", "fps=10,scale=320:-2,scdet=threshold=12", "-f", "null", "-"],
                 loglevel="info").stderr
    return [{"t": round(float(t), 2), "score": round(float(s), 1)}
            for s, t in re.findall(r"lavfi\.scd\.score: ([\d.]+), lavfi\.scd\.time: ([\d.]+)", log)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("--model", default="large-v3-turbo")
    ap.add_argument("--language", help="es. it; di default automatica")
    ap.add_argument("--no-scenes", action="store_true", help="salta i cambi scena: molto più veloce con tante clip")
    ap.add_argument("--extract-frames", metavar="T1,T2", help="griglia di fotogrammi a questi secondi (prima sorgente)")
    a = ap.parse_args()

    pdir = project_dir(a.project)
    videos = sorted(p for p in pdir.iterdir() if p.suffix.lower() in VIDEO_EXT)
    if not videos:
        raise StudioError(f"nessun video in Progetti/{a.project}/")
    sources = {}
    for v in videos:
        sid = re.sub(r"[^A-Za-z0-9_-]+", "_", v.stem).strip("_") or "clip"
        if sid in sources:
            raise StudioError(f"due sorgenti danno lo stesso id '{sid}': rinominane una")
        sources[sid] = v

    out = pdir / "analysis"

    def measure(item):
        sid, v = item
        info = probe(v)
        m = {"file": rel(v), **info}
        if info["has_audio"]:
            extract_wav(v, out / f"{sid}.wav")
            m.update(audio_metrics(out / f"{sid}.wav"))
        m["scenes"] = [] if a.no_scenes else scene_changes(v)
        return sid, m

    with ThreadPoolExecutor(4) as pool:
        metrics = dict(pool.map(measure, sources.items()))
    wavs = [(sid, out / f"{sid}.wav") for sid, m in metrics.items() if m["has_audio"]]
    save_json(out / "metrics.json", {"version": 1, "sources": metrics})

    spoken = transcribe(wavs, a.model, a.language) if wavs else {}
    empty = {"language": None, "device": None, "sentences": [], "words": []}
    save_json(out / "transcript.json", {"version": 1, "model": a.model, "sources": {
        sid: {"file": rel(v), **spoken.get(sid, empty)} for sid, v in sources.items()}})
    for sid, t in spoken.items():
        m = metrics[sid]
        print(f"{sid}: {len(t['words'])} parole ({t['language']}, {t['device']}), {len(m['silences'])} silenzi, "
              f"{len(m['peaks'])} picchi, {len(m['scenes'])} cambi scena")
    print(f"Scritti {rel(out)}/transcript.json e metrics.json")

    if a.extract_frames:
        from look import sheet
        first = next(iter(sources.values()))
        for p in sheet(first, [float(t) for t in a.extract_frames.split(",")], out / "frames", "frames"):
            print(rel(p))


if __name__ == "__main__":
    cli(main)
