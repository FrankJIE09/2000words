"""Generate natural bilingual listening audio for the 2000 Core and 4000 Essential notebooks.

Run with the dedicated environment:
  H:\\Frank\\venvs\\2000words-tts\\Scripts\\python.exe scripts/build_notebook_tts.py
  H:\\Frank\\venvs\\2000words-tts\\Scripts\\python.exe scripts/build_notebook_tts.py --series 4000 --book 1 --loud
Add --limit 5 to create a short preview.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"
CACHE_ROOT = Path(r"H:\Frank\hf-cache\hub")
OUT = ROOT / "output" / "notebook-tts"
VOICES = {"en": "Aiden", "zh": "Serena"}
LANGUAGES = {"en": "English", "zh": "Chinese"}
INSTRUCTIONS = {
    "en": "Read the word clearly in a natural, relaxed, friendly voice, with a normal falling intonation.",
    "zh": "用自然、温和、清晰的语气朗读，语速适中，句尾自然下降。",
}
GAP_MS = 500
BETWEEN_WORDS_MS = 1000


def notebook_specs(series: str, books: list[int] | None) -> list[tuple[int, Path, Path]]:
    if series == "4000":
        wanted = books or list(range(1, 7))
        return [
            (book, ROOT / "notebooks" / f"eew4000-book{book}.json",
             ROOT / "books" / "eew4000" / f"book{book}" / "assets" / "vocab.json")
            for book in wanted
        ]
    wanted = books or list(range(1, 5))
    return [
        (book, ROOT / "notebooks" / f"book{book}.json",
         ROOT / "books" / f"book{book}" / "assets" / "vocab.json")
        for book in wanted
    ]


def focus_ids(series: str, book: int) -> set[str]:
    """IDs that have a star (1 or 2) or a non-empty memory hint."""
    prefix = "eew4000-" if series == "4000" else ""
    stars_path = ROOT / "stars" / f"{prefix}book{book}.json"
    hints_path = ROOT / "hints" / f"{prefix}book{book}.json"
    ids: set[str] = set()
    if stars_path.exists():
        stars = json.loads(stars_path.read_text(encoding="utf-8-sig")).get("stars", {})
        ids |= {k for k, v in stars.items() if isinstance(v, (int, float)) and v > 0}
    if hints_path.exists():
        hints = json.loads(hints_path.read_text(encoding="utf-8-sig")).get("hints", {})
        ids |= {k for k, v in hints.items() if isinstance(v, str) and v.strip()}
    return ids


def load_entries(series: str = "2000", books: list[int] | None = None,
                 focus_only: bool = False) -> list[dict]:
    entries = []
    for book, notebook_path, vocab_path in notebook_specs(series, books):
        notebook = json.loads(notebook_path.read_text(encoding="utf-8-sig"))
        vocab = json.loads(vocab_path.read_text(encoding="utf-8-sig"))
        by_id = {w.get("id"): w for w in vocab.get("words", [])}
        keep = focus_ids(series, book) if focus_only else None
        for item in notebook.get("words", []):
            if keep is not None and item.get("id") not in keep:
                continue
            src = by_id.get(item.get("id"), {})
            word = str(item.get("word") or "").strip()
            zh = str(item.get("zh") or src.get("zh") or "").strip()
            if not word or not zh:
                raise ValueError(f"{series} Book {book}: missing word or Chinese meaning: {item}")
            en_text = "P.E." if word.lower() in {"pe", "p.e."} else word + "."
            zh_text = zh.replace("……", "某某").replace("...", "某某").replace("…", "某某")
            zh_text = re.sub(r"[（）()]", "", zh_text)
            zh_text = zh_text.replace("园领", "圆领")
            if zh == "为...感到遗憾":
                zh_text = "感到遗憾"
            if not zh_text.endswith(("。", "！", "？")):
                zh_text += "。"
            entry = {"series": series, "book": book, "id": item.get("id"), "word": word,
                     "zhText": zh}
            for lang, text in (("en", en_text), ("zh", zh_text)):
                payload = json.dumps(
                    [MODEL, lang, text, VOICES[lang], INSTRUCTIONS[lang]],
                    ensure_ascii=False,
                )
                key = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]
                entry[lang] = {"text": text, "cache": str(OUT / "cache" / f"{lang}-{key}.wav")}
            entries.append(entry)
    if not entries:
        raise ValueError(f"The {series} notebooks are empty.")
    return entries


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as f:
        if f.getnchannels() != 1 or f.getsampwidth() != 2:
            raise ValueError(f"Expected mono 16-bit WAV: {path}")
        sr = f.getframerate()
        data = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2")
    return data.astype(np.float32) / 32768.0, sr


def write_wav(path: Path, data: np.ndarray, sr: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.wav")
    with wave.open(str(tmp), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes((np.clip(data, -1, 1) * 32767).astype("<i2").tobytes())
    tmp.replace(path)


def process_audio(audio: np.ndarray, sr: int) -> np.ndarray:
    x = np.asarray(audio, dtype=np.float32).reshape(-1).copy()
    if not len(x) or not np.isfinite(x).all():
        raise ValueError("Empty or invalid generated audio")
    peak = float(np.max(np.abs(x)))
    if peak < 0.005:
        raise ValueError("Generated audio is silent")
    hop = max(1, int(sr * 0.01))
    padded = np.pad(x, (0, (-len(x)) % hop))
    rms = np.sqrt(np.mean(padded.reshape(-1, hop) ** 2, axis=1))
    threshold = max(0.002, float(np.max(rms)) * 0.018)
    active = np.flatnonzero(rms > threshold)
    if not len(active):
        raise ValueError("No speech detected")
    start = max(0, int(active[0] * hop - sr * 0.025))
    end = min(len(x), int((active[-1] + 1) * hop + sr * 0.045))
    x = x[start:end]
    duration = len(x) / sr
    if duration < 0.15 or duration > 5.0:
        raise ValueError(f"Unexpected speech duration: {duration:.2f}s")
    active_rms = float(np.sqrt(np.mean(rms[active] ** 2)))
    gain = min(0.10 / max(active_rms, 1e-6), 0.89 / max(float(np.max(np.abs(x))), 1e-6))
    x *= gain
    fade = min(int(sr * 0.005), len(x) // 2)
    if fade:
        ramp = np.linspace(0, 1, fade, dtype=np.float32)
        x[:fade] *= ramp
        x[-fade:] *= ramp[::-1]
    return x


def generate(entries: list[dict], batch_size: int) -> None:
    jobs = {}
    for entry in entries:
        for lang in ("en", "zh"):
            job = entry[lang]
            path = Path(job["cache"])
            if path.exists() and path.stat().st_size > 1000:
                continue
            jobs[str(path)] = (lang, job)
    print(f"Pending unique clips: {len(jobs)}", flush=True)
    if not jobs:
        return

    import torch
    from huggingface_hub import snapshot_download
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        # ONNX Runtime is only used by the older 25 Hz tokenizer.
        # The selected 12 Hz model runs entirely on PyTorch.
        import importlib.machinery
        import sys
        import types

        stub = types.ModuleType("onnxruntime")
        stub.__spec__ = importlib.machinery.ModuleSpec("onnxruntime", loader=None)

        def unavailable(name):
            raise AttributeError(f"ONNX Runtime is unavailable: {name}")

        stub.__getattr__ = unavailable
        sys.modules["onnxruntime"] = stub
    from qwen_tts import Qwen3TTSModel

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU is required for this generation script.")
    cache_dir = str(CACHE_ROOT) if CACHE_ROOT.exists() else None
    model_path = snapshot_download(MODEL, cache_dir=cache_dir)
    model = Qwen3TTSModel.from_pretrained(
        model_path,
        device_map="cuda:0",
        dtype=torch.bfloat16,
        attn_implementation="sdpa",
    )
    torch.manual_seed(2000)
    pending = list(jobs.values())
    # Generate each language separately to keep batches uniform.
    pending.sort(key=lambda pair: pair[0])
    started = time.time()
    done = 0

    def run_batch(batch: list, attempt: int = 0) -> None:
        nonlocal done
        try:
            with torch.inference_mode():
                wavs, sr = model.generate_custom_voice(
                    text=[job["text"] for _, job in batch],
                    language=[LANGUAGES[lang] for lang, _ in batch],
                    speaker=[VOICES[lang] for lang, _ in batch],
                    instruct=[INSTRUCTIONS[lang] for lang, _ in batch],
                    max_new_tokens=100,
                )
            if len(wavs) != len(batch):
                raise RuntimeError("Model returned an unexpected number of clips")
        except Exception as exc:
            if attempt >= 3:
                raise
            print(f"Batch failed ({exc}); retrying", flush=True)
            torch.cuda.empty_cache()
            if len(batch) > 1:
                mid = len(batch) // 2
                run_batch(batch[:mid], attempt + 1)
                run_batch(batch[mid:], attempt + 1)
            else:
                run_batch(batch, attempt + 1)
            return

        for (lang, job), audio in zip(batch, wavs):
            try:
                processed = process_audio(audio, sr)
            except ValueError as exc:
                if attempt >= 3:
                    raise RuntimeError(f"Failed to generate {lang}: {job['text']}") from exc
                print(f"Retry {lang} {job['text']}: {exc}", flush=True)
                run_batch([(lang, job)], attempt + 1)
                continue
            write_wav(Path(job["cache"]), processed, sr)
            done += 1

    i = 0
    while i < len(pending):
        lang = pending[i][0]
        batch = []
        while i < len(pending) and len(batch) < batch_size and pending[i][0] == lang:
            batch.append(pending[i])
            i += 1
        run_batch(batch)
        elapsed = time.time() - started
        print(f"Generated {done}/{len(pending)} clips; elapsed {elapsed:.1f}s", flush=True)


def find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise RuntimeError("ffmpeg not found")


def timestamp(seconds: float) -> str:
    ms = round(seconds * 1000)
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def assemble(entries: list[dict], name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    _, sr = read_wav(Path(entries[0]["en"]["cache"]))
    gap = np.zeros(round(sr * GAP_MS / 1000), dtype="<i2")
    between = np.zeros(round(sr * BETWEEN_WORDS_MS / 1000), dtype="<i2")
    timeline = []
    subtitles = []
    position = 0
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        wav_path = Path(tmp) / "combined.wav"
        with wave.open(str(wav_path), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(sr)

            def append(data: np.ndarray) -> None:
                nonlocal position
                out.writeframes(data.astype("<i2", copy=False).tobytes())
                position += len(data)

            for i, entry in enumerate(entries):
                en, en_sr = read_wav(Path(entry["en"]["cache"]))
                zh, zh_sr = read_wav(Path(entry["zh"]["cache"]))
                if en_sr != sr or zh_sr != sr:
                    raise ValueError("Inconsistent sample rates")
                start = position
                append(np.round(en * 32767).astype("<i2"))
                en_end = position
                append(gap)
                zh_start = position
                append(np.round(zh * 32767).astype("<i2"))
                end = position
                if i < len(entries) - 1:
                    append(between)
                timeline.append({
                    "book": entry["book"],
                    "id": entry["id"],
                    "word": entry["word"],
                    "zh": entry["zhText"],
                    "start": start / sr,
                    "englishEnd": en_end / sr,
                    "chineseStart": zh_start / sr,
                    "end": end / sr,
                })
                subtitles.append(
                    f"{i + 1}\n{timestamp(start / sr)} --> {timestamp(end / sr)}\n"
                    f"{entry['word']} — {entry['zhText']}\n"
                )
        mp3 = OUT / f"{name}.mp3"
        temp_mp3 = Path(tmp) / "combined.mp3"
        subprocess.run([
            find_ffmpeg(), "-y", "-v", "error", "-i", str(wav_path),
            "-c:a", "libmp3lame", "-b:a", "192k",
            "-metadata", f"title={name}", str(temp_mp3),
        ], check=True)
        os.replace(temp_mp3, mp3)
    (OUT / f"{name}.srt").write_text("\n".join(subtitles), encoding="utf-8-sig")
    meta = {
        "model": MODEL, "voices": VOICES, "series": entries[0].get("series", "2000"),
        "count": len(entries), "duration": position / sr, "words": timeline,
    }
    (OUT / f"{name}.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {mp3}: {len(entries)} words, {position / sr / 60:.1f} min", flush=True)


def build_loud(name: str) -> None:
    """Render a 1000% (+20 dB) gain version with peak limiting, matching the 2000 loud set."""
    out_dir = OUT / "loud"
    out_dir.mkdir(parents=True, exist_ok=True)
    src = OUT / f"{name}.mp3"
    dest = out_dir / f"{name}-loud.mp3"
    tmp = out_dir / f"{name}.tmp.mp3"
    af = (
        "aresample=96000,volume=10,"
        "alimiter=limit=0.84:attack=5:release=80:level=false:latency=true,"
        "aresample=24000"
    )
    ffmpeg = find_ffmpeg()
    probe_bin = Path(ffmpeg).with_name("ffprobe.exe")
    if not probe_bin.exists():
        probe_bin = Path(shutil.which("ffprobe") or "ffprobe")
    subprocess.run([
        ffmpeg, "-y", "-v", "error", "-i", str(src),
        "-map", "0:a:0", "-map_metadata", "0", "-af", af,
        "-c:a", "libmp3lame", "-b:a", "192k", str(tmp),
    ], check=True)
    probe = subprocess.run(
        [ffmpeg, "-hide_banner", "-nostats",
         "-i", str(tmp), "-af", "loudnorm=I=-14:TP=-1:LRA=11:print_format=json",
         "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    match = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", probe.stderr)
    if not match:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Could not measure loudness for {name}")
    stats = json.loads(match[-1])
    if float(stats["input_tp"]) > -0.5:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Loud render failed true-peak check for {name}: {stats['input_tp']} dBTP")
    os.replace(tmp, dest)
    srt = OUT / f"{name}.srt"
    if srt.exists():
        shutil.copy2(srt, out_dir / f"{name}-loud.srt")
    print(
        f"Wrote {dest}: LUFS {stats['input_i']}, true peak {stats['input_tp']} dBTP",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--series", choices=["2000", "4000"], default="2000")
    parser.add_argument("--book", type=int, default=0, help="single book number; 0 means whole series")
    parser.add_argument("--limit", type=int, default=0, help="create a short preview")
    parser.add_argument("--batch-size", type=int, default=12)
    parser.add_argument("--loud", action="store_true", help="also render 1000%% gain + limiter copies")
    parser.add_argument(
        "--focus-only", action="store_true",
        help="only include words with a star (1 or 2) or a non-empty memory hint",
    )
    args = parser.parse_args()
    if args.batch_size < 1 or args.limit < 0:
        parser.error("batch size must be positive and limit cannot be negative")
    books = [args.book] if args.book else None
    entries = load_entries(args.series, books, focus_only=args.focus_only)
    if args.limit:
        # Include a few tricky single words and Chinese meanings in the preview.
        tricky = {"pe", "bow", "content", "conduct", "regret", "commit"}
        sample = entries[:args.limit]
        seen = {e["id"] for e in sample}
        sample += [e for e in entries if e["word"].lower() in tricky and e["id"] not in seen]
        entries = sample
    print(f"{args.series} notebook entries: {len(entries)}", flush=True)
    generate(entries, args.batch_size)
    prefix = "4000-notebook" if args.series == "4000" else "2000-notebook"
    if args.limit:
        name = f"{prefix}-preview"
        assemble(entries, name)
        if args.loud:
            build_loud(name)
        return
    book_numbers = sorted({e["book"] for e in entries})
    for book in book_numbers:
        subset = [e for e in entries if e["book"] == book]
        if subset:
            name = f"{prefix}-book{book}"
            assemble(subset, name)
            if args.loud:
                build_loud(name)
    if not args.book and len(book_numbers) > 1:
        name = f"{prefix}-all"
        assemble(entries, name)
        if args.loud:
            build_loud(name)


if __name__ == "__main__":
    main()
