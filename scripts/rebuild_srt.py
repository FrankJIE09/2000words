"""Merge any completed per-track JSON transcripts into book.srt (safe to run mid-job)."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OFFSETS = json.loads((ROOT / "data" / "track_offsets.json").read_text(encoding="utf-8"))
PARTIAL = ROOT / "data" / "track_srt"
OUT_SRT = ROOT / "web" / "assets" / "book.srt"
OUT_JSON = ROOT / "data" / "transcript_segments.json"


def usable_text(text: str) -> bool:
    t = (text or "").strip()
    if not t:
        return False
    # Drop Whisper punctuation-only hallucinations (".", ",", "...")
    if not re.search(r"[A-Za-z0-9\u4e00-\u9fff]", t):
        return False
    return True


def ts(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")


def main() -> None:
    by_name = {o["track"]: o for o in OFFSETS}
    all_cues = []
    cue_i = 1
    for meta in OFFSETS:
        partial = PARTIAL / f"{Path(meta['track']).stem}.json"
        if not partial.exists():
            continue
        segs = json.loads(partial.read_text(encoding="utf-8"))
        for seg in segs:
            if not usable_text(seg.get("text", "")):
                continue
            text = seg["text"].strip()
            start = round(meta["start"] + seg["start"], 3)
            end = round(meta["start"] + seg["end"], 3)
            # Drop consecutive duplicate headwords (Whisper often doubles "garage"/"hall")
            if all_cues:
                prev = all_cues[-1]
                same = prev["text"].lower() == text.lower()
                close = abs(start - prev["start"]) < 3.0
                short = len(text.split()) <= 3
                if same and close and short:
                    prev["end"] = max(prev["end"], end)
                    continue
            all_cues.append(
                {
                    "i": cue_i,
                    "track": meta["track"],
                    "start": start,
                    "end": end,
                    "text": text,
                }
            )
            cue_i += 1

    lines = []
    for c in all_cues:
        lines += [str(c["i"]), f"{ts(c['start'])} --> {ts(c['end'])}", c["text"], ""]
    OUT_SRT.parent.mkdir(parents=True, exist_ok=True)
    OUT_SRT.write_text("\n".join(lines), encoding="utf-8")
    OUT_JSON.write_text(json.dumps(all_cues, ensure_ascii=False, indent=2), encoding="utf-8")
    done = sum(1 for m in OFFSETS if (PARTIAL / f"{Path(m['track']).stem}.json").exists())
    print(f"tracks {done}/{len(OFFSETS)}, cues {len(all_cues)} -> {OUT_SRT}")


if __name__ == "__main__":
    main()
