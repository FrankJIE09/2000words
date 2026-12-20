"""
Transcribe Track*.mp3 for one book into absolute SRT + transcript_segments.json.

Usage:
  python scripts/transcribe_book.py 2
  python scripts/transcribe_book.py 2 --device cuda
  python scripts/transcribe_book.py 2 --device cpu
"""
from __future__ import annotations

import argparse
import json
import os
import re
import site
import sys
from pathlib import Path


def _add_nvidia_dll_dirs() -> None:
    """Windows: ctranslate2 CUDA needs cuDNN/cublas DLLs on the loader path."""
    if sys.platform != "win32":
        return
    roots = []
    try:
        roots.append(Path(site.getusersitepackages()))
    except Exception:
        pass
    try:
        roots.extend(Path(p) for p in site.getsitepackages())
    except Exception:
        pass
    for root in roots:
        for sub in (
            "nvidia/cudnn/bin",
            "nvidia/cublas/bin",
            "nvidia/cuda_runtime/bin",
            "nvidia/cufft/bin",
        ):
            p = root / sub
            if p.is_dir():
                os.add_dll_directory(str(p))
                os.environ["PATH"] = str(p) + os.pathsep + os.environ.get("PATH", "")


_add_nvidia_dll_dirs()

from faster_whisper import WhisperModel  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "subtitles_test" / "whisper-small-flat"


def usable_text(text: str) -> bool:
    t = (text or "").strip()
    if not t:
        return False
    return bool(re.search(r"[A-Za-z0-9\u4e00-\u9fff]", t))


def track_key(path: Path) -> int:
    digits = "".join(c for c in path.stem if c.isdigit())
    return int(digits) if digits else 0


def ts(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("book", type=int, choices=[1, 2, 3, 4])
    ap.add_argument("--device", default="cuda", choices=["cuda", "cpu"])
    ap.add_argument(
        "--compute-type",
        default=None,
        help="default: float16 on cuda, int8 on cpu",
    )
    args = ap.parse_args()
    compute_type = args.compute_type or ("float16" if args.device == "cuda" else "int8")

    book_dir = ROOT / "books" / f"book{args.book}"
    tracks_dir = book_dir / "tracks"
    data = book_dir / "data"
    assets = book_dir / "assets"
    offsets_path = data / "track_offsets.json"
    partial_dir = data / "track_srt"
    out_srt = assets / "book.srt"
    out_json = assets / "transcript_segments.json"

    if not offsets_path.exists():
        raise SystemExit(f"missing {offsets_path}; run prepare_book.py first")
    if not MODEL.exists():
        raise SystemExit(f"missing whisper model at {MODEL}")

    offsets = json.loads(offsets_path.read_text(encoding="utf-8"))
    by_name = {o["track"]: o for o in offsets}
    partial_dir.mkdir(parents=True, exist_ok=True)
    assets.mkdir(parents=True, exist_ok=True)

    print(f"Loading model on {args.device}/{compute_type}...", flush=True)
    try:
        model = WhisperModel(str(MODEL), device=args.device, compute_type=compute_type)
    except Exception as e:
        if args.device == "cuda":
            print(f"CUDA load failed ({e}); falling back to cpu/int8", flush=True)
            model = WhisperModel(str(MODEL), device="cpu", compute_type="int8")
        else:
            raise

    all_cues: list[dict] = []
    cue_i = 1
    tracks = sorted(tracks_dir.glob("Track*.mp3"), key=track_key)
    if not tracks:
        raise SystemExit(f"no tracks in {tracks_dir}")

    for track in tracks:
        meta = by_name.get(track.name)
        if not meta:
            print(f"skip {track.name}: not in offsets", flush=True)
            continue
        partial = partial_dir / f"{track.stem}.json"
        if partial.exists():
            segs = json.loads(partial.read_text(encoding="utf-8"))
            print(f"skip cached {track.name} ({len(segs)} segs)", flush=True)
        else:
            print(f"transcribing book{args.book} {track.name} ...", flush=True)
            segments, info = model.transcribe(str(track), language="en", vad_filter=False)
            segs = []
            for seg in segments:
                text = seg.text.strip()
                if not usable_text(text):
                    continue
                segs.append(
                    {
                        "start": round(seg.start, 3),
                        "end": round(seg.end, 3),
                        "text": text,
                    }
                )
                print(f"  [{seg.start:6.2f}-{seg.end:6.2f}] {text}", flush=True)
            partial.write_text(json.dumps(segs, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"  lang={info.language} cues={len(segs)}", flush=True)

        for seg in segs:
            abs_start = meta["start"] + seg["start"]
            abs_end = meta["start"] + seg["end"]
            all_cues.append(
                {
                    "i": cue_i,
                    "track": track.name,
                    "start": round(abs_start, 3),
                    "end": round(abs_end, 3),
                    "text": seg["text"],
                }
            )
            cue_i += 1

    lines: list[str] = []
    for c in all_cues:
        lines.append(str(c["i"]))
        lines.append(f"{ts(c['start'])} --> {ts(c['end'])}")
        lines.append(c["text"])
        lines.append("")
    out_srt.write_text("\n".join(lines), encoding="utf-8")
    out_json.write_text(json.dumps(all_cues, ensure_ascii=False, indent=2), encoding="utf-8")
    (data / "transcript_segments.json").write_text(
        json.dumps(all_cues, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Wrote {len(all_cues)} cues -> {out_srt}", flush=True)
    # Avoid CUDA teardown crash (0xC0000409) after successful write on Windows.
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
