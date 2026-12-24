"""
Cut original book.mp3 segments for an exported notebook JSON and merge into one MP3.

Usage:
  python scripts/clip_notebook.py path/to/notebook-xxxx.json
  python scripts/clip_notebook.py path/to/notebook-xxxx.json -o output/review.mp3
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FFMPEG = None


def resolve_book(book_id: int | None = None) -> Path:
    candidates: list[Path] = []
    if book_id:
        base = ROOT / "books" / f"book{book_id}" / "assets"
        candidates += [base / "book.seekable.mp3", base / "book.mp3"]
    # legacy single-book layout + any books/*
    candidates += [
        ROOT / "web" / "assets" / "book.seekable.mp3",
        ROOT / "web" / "assets" / "book.mp3",
    ]
    for n in (1, 2, 3, 4):
        base = ROOT / "books" / f"book{n}" / "assets"
        candidates += [base / "book.seekable.mp3", base / "book.mp3"]
    seen = set()
    uniq = []
    for p in candidates:
        if p in seen:
            continue
        seen.add(p)
        uniq.append(p)
        if p.exists():
            return p
    raise SystemExit(f"missing book audio; tried: {', '.join(str(p) for p in uniq[:8])}...")


def find_ffmpeg() -> str:
    global FFMPEG
    if FFMPEG:
        return FFMPEG
    candidates = [
        Path(r"C:\Users\Frank\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-full_build\bin\ffmpeg.exe"),
        Path("ffmpeg"),
    ]
    for c in candidates:
        if c.name == "ffmpeg" or c.exists():
            FFMPEG = str(c)
            return FFMPEG
    raise SystemExit("ffmpeg not found")


def run(cmd: list[str]) -> None:
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        print(p.stderr[-2000:], file=sys.stderr)
        raise SystemExit(f"command failed: {' '.join(cmd[:4])}...")


def content_to_media_scale(book_audio: Path) -> float:
    """Map subtitle/offset times onto stretched seekable MP3 when needed."""
    cfg_path = book_audio.parent / "audio_config.json"
    if not cfg_path.exists():
        return 1.0
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception:
        return 1.0
    content = float(cfg.get("totalDuration") or 0)
    media = float(cfg.get("mediaDuration") or 0)
    if content > 1 and media > 1 and abs(media - content) >= 0.5:
        return media / content
    return 1.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("notebook", type=Path)
    ap.add_argument("-o", "--output", type=Path, default=ROOT / "output" / "review.mp3")
    ap.add_argument("--gap", type=float, default=0.35, help="silence between clips (seconds)")
    ap.add_argument("--book", type=int, default=None, help="book id 1-4 (else read from JSON)")
    args = ap.parse_args()

    data = json.loads(args.notebook.read_text(encoding="utf-8"))
    book_id = args.book or data.get("book")
    book = resolve_book(int(book_id) if book_id else None)
    scale = content_to_media_scale(book)
    print(f"using audio {book}", flush=True)
    if abs(scale - 1.0) >= 1e-6:
        print(f"timeline scale {scale:.6f} (seekable longer than offsets)", flush=True)
    # New format: sentences/passages; legacy: words with audio.start/end
    items = data.get("sentences") or data.get("passages") or data.get("words") or []
    if not items:
        raise SystemExit("notebook has no sentences/words")

    ffmpeg = find_ffmpeg()
    args.output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        parts: list[Path] = []
        for i, item in enumerate(items, 1):
            audio = item.get("audio") or {}
            start = audio.get("start", item.get("start"))
            end = audio.get("end", item.get("end"))
            label = item.get("title") or item.get("word") or item.get("text") or f"clip{i}"
            if start is None or end is None:
                print(f"skip {label}: no precise timestamps", flush=True)
                continue
            if end <= start:
                print(f"skip {label}: invalid range", flush=True)
                continue
            media_start = float(start) * scale
            media_end = float(end) * scale
            clip = tmp_path / f"clip_{i:03d}.mp3"
            # re-encode short slices for reliable concat
            run(
                [
                    ffmpeg,
                    "-y",
                    "-ss",
                    f"{media_start:.3f}",
                    "-to",
                    f"{media_end:.3f}",
                    "-i",
                    str(book),
                    "-af",
                    f"afade=t=in:st=0:d=0.05,afade=t=out:st={max(0.05, media_end - media_start - 0.08):.3f}:d=0.08",
                    "-c:a",
                    "libmp3lame",
                    "-q:a",
                    "4",
                    str(clip),
                ]
            )
            parts.append(clip)
            if args.gap > 0:
                gap = tmp_path / f"gap_{i:03d}.mp3"
                run(
                    [
                        ffmpeg,
                        "-y",
                        "-f",
                        "lavfi",
                        "-i",
                        f"anullsrc=r=44100:cl=mono",
                        "-t",
                        f"{args.gap:.3f}",
                        "-c:a",
                        "libmp3lame",
                        "-q:a",
                        "4",
                        str(gap),
                    ]
                )
                parts.append(gap)

        if not parts:
            raise SystemExit("no clips produced; run align_words.py after transcription")

        lst = tmp_path / "list.txt"
        lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
        run(
            [
                ffmpeg,
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(lst),
                "-c",
                "copy",
                str(args.output),
            ]
        )

    print(f"Wrote {args.output} from {len(items)} notebook passages")


if __name__ == "__main__":
    main()
