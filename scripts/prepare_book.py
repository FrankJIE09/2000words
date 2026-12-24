"""
Prepare one 2000 Core book: extract zip → offsets → concat → seekable assets.

Usage:
  python scripts/prepare_book.py 2 --zip "C:/Users/Frank/Downloads/....zip"
  python scripts/prepare_book.py 2 --skip-seekable   # only offsets+concat
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FFMPEG_CANDIDATES = [
    Path(
        r"C:\Users\Frank\AppData\Local\Microsoft\WinGet\Packages"
        r"\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe"
        r"\ffmpeg-8.1.1-full_build\bin\ffmpeg.exe"
    ),
    Path("ffmpeg"),
]


def find_ffmpeg() -> str:
    for c in FFMPEG_CANDIDATES:
        if c.name == "ffmpeg" or c.exists():
            return str(c)
    raise SystemExit("ffmpeg not found")


def find_ffprobe(ffmpeg: str) -> str:
    p = Path(ffmpeg)
    if p.name.lower().startswith("ffmpeg"):
        probe = p.with_name(p.name.replace("ffmpeg", "ffprobe").replace("FFmpeg", "ffprobe"))
        if probe.exists():
            return str(probe)
    return "ffprobe"


def run(cmd: list[str]) -> None:
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        print(p.stderr[-3000:], flush=True)
        raise SystemExit(f"failed: {' '.join(cmd[:5])}...")


def duration(ffprobe: str, path: Path) -> float:
    out = subprocess.check_output(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


def track_key(path: Path) -> int:
    digits = "".join(c for c in path.stem if c.isdigit())
    return int(digits) if digits else 0


def extract_zip(zip_path: Path, tracks_dir: Path) -> None:
    tracks_dir.mkdir(parents=True, exist_ok=True)
    existing = list(tracks_dir.glob("Track*.mp3"))
    if len(existing) >= 80:
        print(f"tracks already present ({len(existing)}), skip extract", flush=True)
        return
    print(f"extracting {zip_path.name} -> {tracks_dir}", flush=True)
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            name = Path(info.filename.replace("\\", "/")).name
            if not name.lower().endswith(".mp3"):
                continue
            if not name.lower().startswith("track"):
                continue
            dest = tracks_dir / name
            if dest.exists() and dest.stat().st_size > 0:
                continue
            with zf.open(info) as src, open(dest, "wb") as dst:
                shutil.copyfileobj(src, dst)
    n = len(list(tracks_dir.glob("Track*.mp3")))
    print(f"  extracted {n} tracks", flush=True)


def build_offsets(tracks_dir: Path, ffprobe: str) -> list[dict]:
    tracks = sorted(tracks_dir.glob("Track*.mp3"), key=track_key)
    if not tracks:
        raise SystemExit(f"no Track*.mp3 in {tracks_dir}")
    offsets = []
    t = 0.0
    for p in tracks:
        d = duration(ffprobe, p)
        offsets.append(
            {
                "track": p.name,
                "start": round(t, 3),
                "duration": round(d, 3),
                "end": round(t + d, 3),
            }
        )
        t += d
    return offsets


def write_concat_list(tracks_dir: Path, list_path: Path, offsets: list[dict]) -> None:
    lines = []
    for o in offsets:
        # ffmpeg concat demuxer: escape single quotes
        path = (tracks_dir / o["track"]).resolve().as_posix().replace("'", "'\\''")
        lines.append(f"file '{path}'")
    list_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("book", type=int, choices=[1, 2, 3, 4])
    ap.add_argument("--zip", type=Path, default=None)
    ap.add_argument("--skip-seekable", action="store_true")
    ap.add_argument("--skip-concat", action="store_true")
    args = ap.parse_args()

    book_dir = ROOT / "books" / f"book{args.book}"
    tracks_dir = book_dir / "tracks"
    assets = book_dir / "assets"
    data = book_dir / "data"
    assets.mkdir(parents=True, exist_ok=True)
    data.mkdir(parents=True, exist_ok=True)

    ffmpeg = find_ffmpeg()
    ffprobe = find_ffprobe(ffmpeg)

    if args.zip:
        extract_zip(args.zip, tracks_dir)
    elif not list(tracks_dir.glob("Track*.mp3")):
        raise SystemExit(f"no tracks and no --zip for book {args.book}")

    offsets = build_offsets(tracks_dir, ffprobe)
    (data / "track_offsets.json").write_text(
        json.dumps(offsets, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (assets / "track_offsets.json").write_text(
        json.dumps(offsets, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    total = offsets[-1]["end"]
    print(f"offsets: {len(offsets)} tracks, total {total:.1f}s", flush=True)

    book_mp3 = assets / "book.mp3"
    seekable = assets / "book.seekable.mp3"

    if not args.skip_concat:
        if book_mp3.exists() and book_mp3.stat().st_size > 1_000_000:
            print(f"skip concat (exists {book_mp3})", flush=True)
        else:
            lst = data / "concat_list.txt"
            write_concat_list(tracks_dir, lst, offsets)
            print("concat book.mp3 ...", flush=True)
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
                    str(book_mp3),
                ]
            )
            print(f"  wrote {book_mp3}", flush=True)

    if not args.skip_seekable:
        src = book_mp3 if book_mp3.exists() else None
        if not src:
            raise SystemExit("need book.mp3 before seekable")
        # Stream-copy only: lame re-encode stretched duration ~14s and desynced
        # subtitles (linear drift; ~8s by Book1 Unit 10). Keep offset timeline.
        need_write = True
        if seekable.exists() and seekable.stat().st_size > 1_000_000:
            try:
                dur = duration(ffprobe, seekable)
            except Exception:
                dur = 0.0
            if abs(dur - total) < 0.5:
                print(f"skip seekable (exists, duration OK {dur:.3f}s)", flush=True)
                need_write = False
            else:
                print(
                    f"rebuild seekable (duration {dur:.3f}s != offsets {total:.3f}s)",
                    flush=True,
                )
        if need_write:
            print("write book.seekable.mp3 (stream copy) ...", flush=True)
            run(
                [
                    ffmpeg,
                    "-y",
                    "-i",
                    str(src),
                    "-c",
                    "copy",
                    str(seekable),
                ]
            )
            print(f"  wrote {seekable}", flush=True)

    try:
        media_dur = duration(ffprobe, seekable) if seekable.exists() else total
    except Exception:
        media_dur = total
    cfg = {
        "book": args.book,
        "title": f"2000 Core English Words {args.book}",
        "bookAudio": "./book.seekable.mp3",
        "totalDuration": total,
        "mediaDuration": round(media_dur, 6),
    }
    (assets / "audio_config.json").write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    words = assets / "words.json"
    if not words.exists():
        words.write_text(
            json.dumps(
                {"book": args.book, "words": []},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    print(f"book{args.book} prepare done -> {assets}", flush=True)


if __name__ == "__main__":
    main()
