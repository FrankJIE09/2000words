"""
Prepare one 4000 Essential book: copy tracks → offsets → concat → seekable assets.

Usage:
  python scripts/prepare_eew4000.py 1
  python scripts/prepare_eew4000.py --all
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from book_paths import ROOT, assets_dir, book_dir
from prepare_book import (
    build_offsets,
    duration,
    find_ffmpeg,
    find_ffprobe,
    run,
    write_concat_list,
)

AUDIO_ROOT = ROOT / "4000-essential" / "audio"


def source_dir(book: int) -> Path:
    base = AUDIO_ROOT / f"book{book}"
    nested = {
        2: base / "4000EEW_2_audio",
        3: base / "4000EEW_3",
    }
    cand = nested.get(book)
    if cand and cand.is_dir():
        return cand
    return base


def source_track(src_dir: Path, unit: int, part: int) -> Path:
    exact = src_dir / f"Track{unit}-{part}.mp3"
    if exact.exists():
        return exact
    matches = sorted(src_dir.glob(f"Track{unit}-{part}*.mp3"))
    preferred = [p for p in matches if "After 202506" in p.name]
    if preferred:
        return preferred[0]
    usable = [p for p in matches if "Before " not in p.name]
    if usable:
        return usable[0]
    raise SystemExit(f"missing Track{unit}-{part} in {src_dir}")


def copy_tracks(book: int, tracks_dir: Path) -> None:
    src_dir = source_dir(book)
    tracks_dir.mkdir(parents=True, exist_ok=True)
    for unit in range(1, 31):
        for part in (1, 2):
            src = source_track(src_dir, unit, part)
            dest = tracks_dir / f"Track{unit:02d}-{part}.mp3"
            if dest.exists() and dest.stat().st_size == src.stat().st_size:
                continue
            shutil.copy2(src, dest)
    n = len(list(tracks_dir.glob("Track*.mp3")))
    print(f"book{book}: {n} tracks in {tracks_dir}", flush=True)
    if n != 60:
        raise SystemExit(f"expected 60 tracks for 4000 book {book}, got {n}")


def prepare_book(book: int, skip_seekable: bool = False, skip_concat: bool = False) -> None:
    dest = book_dir("4000", book)
    tracks_dir = dest / "tracks"
    assets = assets_dir("4000", book)
    data = dest / "data"
    assets.mkdir(parents=True, exist_ok=True)
    data.mkdir(parents=True, exist_ok=True)

    ffmpeg = find_ffmpeg()
    ffprobe = find_ffprobe(ffmpeg)
    copy_tracks(book, tracks_dir)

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

    if not skip_concat:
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

    if not skip_seekable:
        if not book_mp3.exists():
            raise SystemExit("need book.mp3 before seekable")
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
                    str(book_mp3),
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
        "series": "4000",
        "book": book,
        "title": f"4000 Essential English Words {book}",
        "unitCount": 30,
        "tracksPerUnit": 2,
        "introTracks": 0,
        "audioDir": "../tracks/",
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
            json.dumps({"series": "4000", "book": book, "words": []}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    print(f"4000 book{book} prepare done -> {assets}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("book", nargs="?", type=int, choices=[1, 2, 3, 4, 5, 6])
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--skip-seekable", action="store_true")
    ap.add_argument("--skip-concat", action="store_true")
    args = ap.parse_args()
    books = [1, 2, 3, 4, 5, 6] if args.all or not args.book else [args.book]
    for n in books:
        prepare_book(n, skip_seekable=args.skip_seekable, skip_concat=args.skip_concat)


if __name__ == "__main__":
    main()
