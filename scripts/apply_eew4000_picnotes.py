# -*- coding: utf-8 -*-
"""Merge picture-to-word captions (小字) into 4000 Essential scene catalogs.

Notes live in output/_vlm_work/notes_b{book}.json as {"word": "中文图解"}.
They are stored in scenes/eew4000-book{book}.json under each scene's
"notes" object. Words without a note show nothing extra on the card.

Usage:
  python scripts/apply_eew4000_picnotes.py
  python scripts/apply_eew4000_picnotes.py --book 1
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "output" / "_vlm_work"


def apply_book(book: int) -> dict:
    notes_path = WORK / f"notes_b{book}.json"
    if not notes_path.exists():
        return {"book": book, "skipped": "no notes file"}
    notes = json.loads(notes_path.read_text(encoding="utf-8"))
    notes = {str(k).strip().lower(): str(v).strip() for k, v in notes.items() if str(v).strip()}
    catalog_path = ROOT / "scenes" / f"eew4000-book{book}.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    catalog_words = set()
    applied = 0
    for scene in catalog.get("scenes") or []:
        scene_notes = {}
        for word in scene.get("words") or []:
            key = str(word).lower()
            catalog_words.add(key)
            if key in notes:
                scene_notes[key] = notes[key]
                applied += 1
        if scene_notes:
            scene["notes"] = scene_notes
        else:
            scene.pop("notes", None)
    unknown = sorted(set(notes) - catalog_words)
    if unknown:
        raise SystemExit(f"book {book}: unknown note words: {unknown[:20]}")
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"book": book, "notes": len(notes), "appliedEntries": applied}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", type=int, choices=range(1, 7))
    args = ap.parse_args()
    books = [args.book] if args.book else list(range(1, 7))
    for book in books:
        print(json.dumps(apply_book(book), ensure_ascii=False))


if __name__ == "__main__":
    main()
