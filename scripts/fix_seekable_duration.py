"""
Repair book.seekable.mp3 when lame re-encode stretched duration vs track_offsets.

Uses ffmpeg atempo so media length matches offsets (subtitle timeline). Prefer
rebuilding via prepare_book.py stream-copy when original tracks exist.

Usage:
  python scripts/fix_seekable_duration.py 3
  python scripts/fix_seekable_duration.py --all
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def find_ffmpeg() -> str:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    for c in ("ffmpeg",):
        if shutil.which(c):
            return c
    raise SystemExit("ffmpeg not found (install ffmpeg or imageio-ffmpeg)")


def probe_duration(ffmpeg: str, path: Path) -> float:
    out = subprocess.check_output(
        [
            ffmpeg,
            "-i",
            str(path),
            "-f",
            "null",
            "-",
        ],
        stderr=subprocess.STDOUT,
        text=True,
    )
    # Fallback: afinfo on mac
    try:
        info = subprocess.check_output(["afinfo", str(path)], text=True)
        for line in info.splitlines():
            if "estimated duration" in line:
                return float(line.split(":")[1].strip().split()[0])
    except Exception:
        pass
    for line in out.splitlines():
        if "Duration:" in line:
            # Duration: HH:MM:SS.xx
            part = line.split("Duration:")[1].split(",")[0].strip()
            h, m, s = part.split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    raise SystemExit(f"cannot probe duration: {path}")


def afinfo_duration(path: Path) -> float:
    info = subprocess.check_output(["afinfo", str(path)], text=True)
    for line in info.splitlines():
        if "estimated duration" in line:
            return float(line.split(":")[1].strip().split()[0])
    raise SystemExit(f"afinfo failed: {path}")


def fix_book(book: int, ffmpeg: str, force: bool = False) -> None:
    assets = ROOT / "books" / f"book{book}" / "assets"
    seekable = assets / "book.seekable.mp3"
    offsets = json.loads((assets / "track_offsets.json").read_text(encoding="utf-8"))
    total = float(offsets[-1]["end"])
    if not seekable.exists():
        raise SystemExit(f"missing {seekable}")

    try:
        media = afinfo_duration(seekable)
    except Exception:
        media = probe_duration(ffmpeg, seekable)

    delta = media - total
    print(f"book{book}: offsets={total:.3f}s media={media:.3f}s delta={delta:+.3f}s", flush=True)
    if abs(delta) < 0.5 and not force:
        print("  OK — no repair needed", flush=True)
        _write_cfg(assets, book, total, media)
        return

    scale = media / total
    # speed up (>1) to shrink stretched file back to offset length
    af = f"atempo={scale:.8f}"
    out = assets / "book.seekable.fixed.mp3"
    bak = assets / "book.seekable.stretched.bak.mp3"
    if not bak.exists():
        shutil.copy2(seekable, bak)
        print(f"  backup -> {bak.name}", flush=True)

    print(f"  atempo scale={scale:.6f} ...", flush=True)
    p = subprocess.run(
        [ffmpeg, "-y", "-i", str(seekable), "-filter:a", af, "-c:a", "libmp3lame", "-q:a", "2", str(out)],
        capture_output=True,
        text=True,
    )
    if p.returncode != 0:
        print(p.stderr[-2000:], file=sys.stderr)
        raise SystemExit("ffmpeg failed")

    new_dur = afinfo_duration(out)
    shutil.move(str(out), str(seekable))
    print(f"  wrote seekable duration={new_dur:.3f}s (err {new_dur - total:+.3f}s)", flush=True)
    _write_cfg(assets, book, total, new_dur)


def _write_cfg(assets: Path, book: int, total: float, media: float) -> None:
    cfg_path = assets / "audio_config.json"
    cfg = {}
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    cfg.update(
        {
            "book": book,
            "title": f"2000 Core English Words {book}",
            "bookAudio": "./book.seekable.mp3",
            "totalDuration": total,
            "mediaDuration": round(media, 6),
        }
    )
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("book", nargs="?", type=int, help="book id 1-4")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    ffmpeg = find_ffmpeg()
    books = [1, 2, 3, 4] if args.all else [args.book]
    if not books or books[0] is None:
        raise SystemExit("pass book id or --all")
    for b in books:
        fix_book(b, ffmpeg, force=args.force)


if __name__ == "__main__":
    main()
