"""Transcribe each Track*.mp3 and merge into one SRT with absolute timestamps."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from faster_whisper import WhisperModel


def usable_text(text: str) -> bool:
    t = (text or "").strip()
    if not t:
        return False
    if not re.search(r"[A-Za-z0-9\u4e00-\u9fff]", t):
        return False
    return True

ROOT = Path(__file__).resolve().parents[1]
AUDIO_DIR = next(ROOT.glob("2000 Core English Words 1 MP3*"))
OFFSETS = ROOT / "data" / "track_offsets.json"
OUT_SRT = ROOT / "web" / "assets" / "book.srt"
OUT_JSON = ROOT / "data" / "transcript_segments.json"
MODEL = ROOT / "subtitles_test" / "whisper-small-flat"
PARTIAL_DIR = ROOT / "data" / "track_srt"


def ts(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")


def main() -> None:
    offsets = json.loads(OFFSETS.read_text(encoding="utf-8"))
    by_name = {o["track"]: o for o in offsets}
    PARTIAL_DIR.mkdir(parents=True, exist_ok=True)

    print("Loading model...", flush=True)
    model = WhisperModel(str(MODEL), device="cpu", compute_type="int8")

    all_cues: list[dict] = []
    cue_i = 1

    tracks = sorted(AUDIO_DIR.glob("Track*.mp3"), key=lambda p: int("".join(c for c in p.stem if c.isdigit())))
    for track in tracks:
        meta = by_name[track.name]
        partial = PARTIAL_DIR / f"{track.stem}.json"
        if partial.exists():
            segs = json.loads(partial.read_text(encoding="utf-8"))
            print(f"skip cached {track.name} ({len(segs)} segs)", flush=True)
        else:
            print(f"transcribing {track.name} ...", flush=True)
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
    OUT_SRT.parent.mkdir(parents=True, exist_ok=True)
    OUT_SRT.write_text("\n".join(lines), encoding="utf-8")
    OUT_JSON.write_text(json.dumps(all_cues, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {len(all_cues)} cues -> {OUT_SRT}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
