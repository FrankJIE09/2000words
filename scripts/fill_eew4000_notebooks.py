"""Pre-populate 4000 Essential notebooks with every vocab word.

Does not touch 2000 Core notebooks/book1.json .. book4.json.

Usage:
  python scripts/fill_eew4000_notebooks.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from book_paths import ROOT, assets_dir, notebook_path


def notebook_item(item: dict) -> dict:
    audio = item.get("audio") or {}
    return {
        "id": item.get("id"),
        "word": item.get("word"),
        "description": item.get("description") or "",
        "example": item.get("example") or "",
        "zh": item.get("zh") or "",
        "zhAudio": item.get("zhAudio") or "",
        "phonetic": item.get("phoneticUS") or item.get("phonetic") or "",
        "phoneticUS": item.get("phoneticUS") or item.get("phonetic") or "",
        "phoneticUK": item.get("phoneticUK") or "",
        "unit": item.get("unit") or 0,
        "part": item.get("part") or 1,
        "theme": item.get("theme") or "",
        "track": item.get("track"),
        "audio": {
            "start": audio.get("start"),
            "end": audio.get("end"),
        },
    }


def fill_book(book: int) -> dict:
    vocab = json.loads((assets_dir("4000", book) / "vocab.json").read_text(encoding="utf-8"))
    words = [notebook_item(w) for w in vocab.get("words") or [] if w.get("word")]
    data = {
        "series": "4000",
        "book": book,
        "type": "words",
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "count": len(words),
        "words": words,
    }
    path = notebook_path("4000", book)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    stars = ROOT / "stars" / f"eew4000-book{book}.json"
    hints = ROOT / "hints" / f"eew4000-book{book}.json"
    if not stars.exists():
        stars.write_text(
            json.dumps({"series": "4000", "book": book, "updatedAt": None, "stars": {}}, indent=2)
            + "\n",
            encoding="utf-8",
        )
    if not hints.exists():
        hints.write_text(
            json.dumps({"series": "4000", "book": book, "updatedAt": None, "hints": {}}, indent=2)
            + "\n",
            encoding="utf-8",
        )
    return data


def main() -> None:
    for book in range(1, 7):
        data = fill_book(book)
        print(f"4000 book{book}: notebook {data['count']} words", flush=True)


if __name__ == "__main__":
    main()
