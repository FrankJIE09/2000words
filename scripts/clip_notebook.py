"""
Cut original book audio for an exported notebook JSON and merge into one MP3.

Each word is original English, then the Chinese gloss clip when present.
All pieces are normalized to 44.1 kHz stereo so players do not skip later parts.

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
FFPROBE = None
SAMPLE_RATE = 44100
CHANNELS = 2


def resolve_book(book_id: int | None = None, series: str = "2000") -> Path:
    candidates: list[Path] = []
    if book_id:
        if str(series) == "4000":
            base = ROOT / "books" / "eew4000" / f"book{book_id}" / "assets"
        else:
            base = ROOT / "books" / f"book{book_id}" / "assets"
        candidates += [base / "book.seekable.mp3", base / "book.mp3"]
    candidates += [
        ROOT / "web" / "assets" / "book.seekable.mp3",
        ROOT / "web" / "assets" / "book.mp3",
    ]
    for n in (1, 2, 3, 4):
        base = ROOT / "books" / f"book{n}" / "assets"
        candidates += [base / "book.seekable.mp3", base / "book.mp3"]
    for n in (1, 2, 3, 4, 5, 6):
        base = ROOT / "books" / "eew4000" / f"book{n}" / "assets"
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
    global FFMPEG, FFPROBE
    if FFMPEG:
        return FFMPEG
    candidates = [
        Path(r"C:\Users\Frank\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-full_build\bin\ffmpeg.exe"),
        Path("ffmpeg"),
    ]
    for c in candidates:
        if c.name == "ffmpeg" or c.exists():
            FFMPEG = str(c)
            probe = Path(FFMPEG).with_name("ffprobe.exe")
            FFPROBE = str(probe) if probe.exists() else "ffprobe"
            return FFMPEG
    raise SystemExit("ffmpeg not found")


def run(cmd: list[str]) -> None:
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        print(p.stderr[-2000:], file=sys.stderr)
        raise SystemExit(f"command failed: {' '.join(cmd[:4])}...")


def probe_duration(path: Path) -> float:
    find_ffmpeg()
    p = subprocess.run(
        [
            FFPROBE,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    try:
        return float((p.stdout or "").strip())
    except ValueError:
        return 0.0


def content_to_media_scale(book_audio: Path) -> float:
    """Map subtitle/offset times onto the actual seekable file duration."""
    cfg_path = book_audio.parent / "audio_config.json"
    content = 0.0
    media = probe_duration(book_audio)
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            content = float(cfg.get("totalDuration") or 0)
            if media <= 1:
                media = float(cfg.get("mediaDuration") or 0)
        except Exception:
            pass
    if content > 1 and media > 1 and abs(media - content) >= 0.5:
        return media / content
    return 1.0


def load_tracks(book_audio: Path) -> tuple[Path | None, dict[str, dict]]:
    tracks_dir = book_audio.parent.parent / "tracks"
    offsets_path = book_audio.parent / "track_offsets.json"
    if not tracks_dir.is_dir() or not offsets_path.exists():
        return None, {}
    try:
        rows = json.loads(offsets_path.read_text(encoding="utf-8"))
    except Exception:
        return None, {}
    by_name = {}
    for row in rows:
        name = row.get("track")
        if name:
            by_name[str(name)] = row
    return tracks_dir, by_name


def resolve_source(
    item: dict,
    start: float,
    end: float,
    book_audio: Path,
    scale: float,
    tracks_dir: Path | None,
    tracks: dict[str, dict],
) -> tuple[Path, float, float]:
    track_name = item.get("track")
    if tracks_dir and track_name and track_name in tracks:
        info = tracks[track_name]
        track_path = tracks_dir / track_name
        t0 = float(info.get("start") or 0)
        t1 = float(info.get("end") or (t0 + float(info.get("duration") or 0)))
        if track_path.exists() and start >= t0 - 0.05 and end <= t1 + 0.05:
            return track_path, max(0.0, start - t0), max(0.05, end - t0)
    return book_audio, float(start) * scale, float(end) * scale


def encode_slice(ffmpeg: str, src: Path, start: float, end: float, dest: Path) -> None:
    duration = max(0.05, end - start)
    # Reset timestamps after accurate seek so filters/encoders do not see the
    # original file clock. Keep the cut dry; fades previously muted the slice.
    run(
        [
            ffmpeg,
            "-y",
            "-i",
            str(src),
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{duration:.3f}",
            "-af",
            "asetpts=PTS-STARTPTS",
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            str(CHANNELS),
            "-c:a",
            "libmp3lame",
            "-q:a",
            "4",
            str(dest),
        ]
    )


def encode_file(ffmpeg: str, src: Path, dest: Path) -> None:
    run(
        [
            ffmpeg,
            "-y",
            "-i",
            str(src),
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            str(CHANNELS),
            "-c:a",
            "libmp3lame",
            "-q:a",
            "4",
            str(dest),
        ]
    )


def encode_gap(ffmpeg: str, seconds: float, dest: Path) -> None:
    run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=r={SAMPLE_RATE}:cl=stereo",
            "-t",
            f"{seconds:.3f}",
            "-c:a",
            "libmp3lame",
            "-q:a",
            "4",
            str(dest),
        ]
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("notebook", type=Path)
    ap.add_argument("-o", "--output", type=Path, default=ROOT / "output" / "review.mp3")
    ap.add_argument("--gap", type=float, default=0.35, help="silence between clips (seconds)")
    ap.add_argument("--book", type=int, default=None, help="book id 1-4 (else read from JSON)")
    args = ap.parse_args()

    data = json.loads(args.notebook.read_text(encoding="utf-8"))
    book_id = args.book or data.get("book")
    series = str(data.get("series") or "2000")
    book = resolve_book(int(book_id) if book_id else None, series)
    scale = content_to_media_scale(book)
    tracks_dir, tracks = load_tracks(book)
    print(f"using audio {book}", flush=True)
    if tracks_dir:
        print(f"prefer original tracks in {tracks_dir}", flush=True)
    if abs(scale - 1.0) >= 1e-6:
        print(f"timeline scale {scale:.6f} (seekable duration differs from offsets)", flush=True)
    items = data.get("words") or data.get("sentences") or data.get("passages") or []
    if not items:
        raise SystemExit("notebook has no words")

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
            src, media_start, media_end = resolve_source(
                item, float(start), float(end), book, scale, tracks_dir, tracks
            )
            clip = tmp_path / f"clip_{i:03d}.mp3"
            print(f"clip {label}: {src.name} {media_start:.3f}-{media_end:.3f}", flush=True)
            encode_slice(ffmpeg, src, media_start, media_end, clip)
            parts.append(clip)
            zh_rel = item.get("zhAudio") or ""
            zh_path = None
            if zh_rel:
                rel = zh_rel[2:] if zh_rel.startswith("./") else zh_rel
                candidate = book.parent / rel
                if candidate.exists():
                    zh_path = candidate
            if zh_path is not None:
                zh_clip = tmp_path / f"zh_{i:03d}.mp3"
                encode_file(ffmpeg, zh_path, zh_clip)
                parts.append(zh_clip)
            elif item.get("zh"):
                print(f"missing Chinese audio for {label}", flush=True)
            if args.gap > 0:
                gap = tmp_path / f"gap_{i:03d}.mp3"
                encode_gap(ffmpeg, args.gap, gap)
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
                "-ar",
                str(SAMPLE_RATE),
                "-ac",
                str(CHANNELS),
                "-c:a",
                "libmp3lame",
                "-q:a",
                "4",
                str(args.output),
            ]
        )

    print(f"Wrote {args.output} from {len(items)} notebook words")


if __name__ == "__main__":
    main()
