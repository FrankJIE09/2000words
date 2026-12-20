"""Parse scraped unit texts into words.json."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw_units.json"
OUT = ROOT / "web" / "assets" / "words.json"
OFFSETS = ROOT / "data" / "track_offsets.json"

POS = r"(?:n|v|adj|adv|prep|det|conj|pron|interj)\."
# Headwords in the source text are lowercase (multi-word like "living room" allowed).
WORD = r"[a-z][a-z\-]*(?:\s+[a-z][a-z\-]*){0,2}"
ENTRY_RE = re.compile(
    rf"(?P<word>{WORD})\s+(?P<pos>{POS})\s+(?P<body>.+?)(?=(?:\s+{WORD}\s+{POS})|$)",
    re.S,
)


def split_def_example(body: str) -> tuple[str, str]:
    body = re.sub(r"\s+", " ", body).strip(" .")
    # Usually: Definition. Example.
    parts = re.split(r"(?<=\.)\s+(?=[A-Z\"])", body + ("" if body.endswith(".") else "."))
    parts = [p.strip() for p in parts if p.strip()]
    if not parts:
        return body, ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


def unit_tracks(unit: int, offsets: list[dict]) -> dict:
    # Track01 intro; each unit uses 5 consecutive tracks starting at Track02
    start_idx = 1 + (unit - 1) * 5  # 0-based into offsets list of Track01..81
    chunk = offsets[start_idx : start_idx + 5]
    if len(chunk) < 5:
        return {}
    # Heuristic roles by relative length inside the unit
    by_dur = sorted(chunk, key=lambda x: x["duration"], reverse=True)
    defs = by_dur[0]  # longest ~ definitions
    reading = by_dur[1] if len(by_dur) > 1 else by_dur[0]
    words_list = min(chunk, key=lambda x: abs(x["duration"] - 46))
    return {
        "tracks": [c["track"] for c in chunk],
        "unitStart": chunk[0]["start"],
        "unitEnd": chunk[-1]["end"],
        "wordListTrack": words_list["track"],
        "wordListStart": words_list["start"],
        "wordListEnd": words_list["end"],
        "definitionTrack": defs["track"],
        "definitionStart": defs["start"],
        "definitionEnd": defs["end"],
        "readingTrack": reading["track"],
        "readingStart": reading["start"],
        "readingEnd": reading["end"],
    }


def main() -> None:
    raw = json.loads(RAW.read_text(encoding="utf-8"))
    offsets = json.loads(OFFSETS.read_text(encoding="utf-8"))
    words = []
    wid = 1
    for unit_doc in sorted(raw, key=lambda x: x["unit"] or 0):
        unit = unit_doc["unit"]
        text = unit_doc["text"]
        # Focus on the vocabulary block
        m = re.search(rf"UNIT\s*0?{unit}\b[\s\S]+", text, re.I)
        block = m.group(0) if m else text
        # Cut reading title-ish trailing if present: lines of long prose without pos tags
        theme = ""
        tm = re.search(rf"UNIT\s*0?{unit}\s+([A-Z][A-Z& /]{{1,40}})", block)
        if tm:
            theme = re.sub(r"\s+", " ", tm.group(1)).replace("&", " & ").strip(" &")
            theme = re.sub(r"\s+", " ", theme)

        # Drop the unit title line so theme words are not parsed as headwords.
        block = re.sub(rf"UNIT\s*0?{unit}\s+[A-Z][A-Z& /]{{1,40}}", " ", block, count=1)

        track_meta = unit_tracks(unit, offsets)
        for em in ENTRY_RE.finditer(block):
            word = re.sub(r"\s+", " ", em.group("word")).strip().lower()
            pos = em.group("pos")
            definition, example = split_def_example(em.group("body"))
            if len(word) < 2 or len(definition) < 8:
                continue
            # skip garbage from page chrome
            if word in {"unit", "core", "english", "words", "book"}:
                continue
            words.append(
                {
                    "id": f"w{wid:04d}",
                    "unit": unit,
                    "theme": theme,
                    "word": word,
                    "pos": pos,
                    "definition": definition,
                    "example": example,
                    "audio": {
                        # filled precisely after SRT alignment; provisional = whole definition track slice later
                        "start": None,
                        "end": None,
                        "unitStart": track_meta.get("unitStart"),
                        "unitEnd": track_meta.get("unitEnd"),
                        "definitionStart": track_meta.get("definitionStart"),
                        "definitionEnd": track_meta.get("definitionEnd"),
                    },
                    "tracks": track_meta.get("tracks", []),
                }
            )
            wid += 1

    OUT.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "book": "2000 Core English Words 1",
        "wordCount": len(words),
        "words": words,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {len(words)} words -> {OUT}")


if __name__ == "__main__":
    main()
