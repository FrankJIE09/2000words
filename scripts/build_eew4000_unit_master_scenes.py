# -*- coding: utf-8 -*-
"""Deploy one AI master illustration per unit for 4000 Essential Books 1–6.

Existing Book 1 scene images stay on disk. When a unit master exists, every
target word of that unit uses that one picture on the flip-card page.

    scenes/eew4000-bookN/unit/unit_uXX.jpg

Usage:
  python scripts/build_eew4000_unit_master_scenes.py
  python scripts/build_eew4000_unit_master_scenes.py --book 1
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SCENES = ROOT / "scenes"
WIDTH = 1280
HEIGHT = 720
UNITS = 30


def is_unit_master(scene: dict) -> bool:
    return str(scene.get("id", "")).startswith("unit_")


def load_vocab(book: int) -> list[dict]:
    path = ROOT / "books" / "eew4000" / f"book{book}" / "assets" / "vocab.json"
    return json.loads(path.read_text(encoding="utf-8"))["words"]


def unit_words(vocab: list[dict], unit: int) -> list[str]:
    words: list[str] = []
    seen: set[str] = set()
    for item in vocab:
        if int(item["unit"]) != unit:
            continue
        word = str(item["word"])
        key = word.lower()
        if key in seen:
            continue
        seen.add(key)
        words.append(word)
    return words


def unit_theme(vocab: list[dict], unit: int) -> str:
    for item in vocab:
        if int(item["unit"]) == unit:
            return str(item.get("theme") or "")
    return ""


def catalog_path(book: int) -> Path:
    return SCENES / f"eew4000-book{book}.json"


def image_path(book: int, unit: int) -> Path:
    return SCENES / f"eew4000-book{book}" / "unit" / f"unit_u{unit:02d}.jpg"


def load_unit_boxes(book: int) -> dict[str, dict[str, list[int]]]:
    path = SCENES / f"eew4000_unit_boxes_book{book}.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    cleaned: dict[str, dict[str, list[int]]] = {}
    for scene_id, words in data.items():
        cleaned[str(scene_id)] = {}
        for word, box in (words or {}).items():
            if not isinstance(box, list) or len(box) != 4:
                raise ValueError(f"{path.name} {scene_id} {word}: box must be [x0, y0, x1, y1]")
            x0, y0, x1, y1 = (int(v) for v in box)
            if not (0 <= x0 < x1 <= WIDTH and 0 <= y0 < y1 <= HEIGHT):
                raise ValueError(f"{path.name} {scene_id} {word}: invalid box {box}")
            cleaned[str(scene_id)][str(word)] = [x0, y0, x1, y1]
    return cleaned


def load_existing_catalog(book: int) -> dict:
    path = catalog_path(book)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {
        "series": "4000",
        "book": book,
        "title": f"4000 Essential English Words {book}",
        "width": WIDTH,
        "height": HEIGHT,
        "scenes": [],
    }


def rebuild_book(book: int) -> dict:
    catalog = load_existing_catalog(book)
    originals = [scene for scene in (catalog.get("scenes") or []) if not is_unit_master(scene)]
    old_notes = {}
    for scene in catalog.get("scenes") or []:
        notes = scene.get("notes")
        if notes:
            old_notes[str(scene.get("id"))] = notes
    vocab = load_vocab(book)
    unit_boxes = load_unit_boxes(book)
    unit_scenes: list[dict] = []
    covered = 0
    for unit in range(1, UNITS + 1):
        dest = image_path(book, unit)
        if not dest.exists():
            continue
        image = Image.open(dest)
        if image.size != (WIDTH, HEIGHT):
            raise ValueError(f"{dest} size {image.size}, expected {(WIDTH, HEIGHT)}")
        words = unit_words(vocab, unit)
        if len(words) != 20:
            raise ValueError(f"book{book} unit {unit}: expected 20 words, got {len(words)}")
        covered += len(words)
        theme = unit_theme(vocab, unit)
        title = f"Unit {unit} · {theme} 总图" if theme else f"Unit {unit} 总图"
        scene_id = f"unit_u{unit:02d}"
        scene = {
            "id": scene_id,
            "title": title,
            "units": [unit],
            "image": f"scenes/eew4000-book{book}/unit/unit_u{unit:02d}.jpg",
            "words": words,
        }
        boxes = unit_boxes.get(scene_id) or {}
        if boxes:
            missing_boxes = [word for word in words if word not in boxes and word.lower() not in boxes]
            if missing_boxes:
                raise ValueError(f"book{book} {scene_id} missing boxes: {missing_boxes}")
            extra = [word for word in boxes if word not in words]
            if extra:
                raise ValueError(f"book{book} {scene_id} extra boxes: {extra}")
            scene["boxes"] = {word: boxes[word] if word in boxes else boxes[word.lower()] for word in words}
        if old_notes.get(scene_id):
            scene["notes"] = {word: old_notes[scene_id][word] for word in words if word in old_notes[scene_id]}
        unit_scenes.append(scene)
    catalog["series"] = "4000"
    catalog["book"] = book
    catalog["title"] = catalog.get("title") or f"4000 Essential English Words {book}"
    catalog["width"] = WIDTH
    catalog["height"] = HEIGHT
    catalog["scenes"] = originals + unit_scenes
    catalog["count"] = len(catalog["scenes"])
    catalog_path(book).write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "book": book,
        "original_scenes": len(originals),
        "unit_scenes": len(unit_scenes),
        "covered_words": covered,
        "catalog_scenes": len(catalog["scenes"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--book", type=int, default=0)
    args = parser.parse_args()
    books = [args.book] if args.book else list(range(1, 7))
    for book in books:
        report = rebuild_book(book)
        print(
            f"eew4000-book{report['book']}: orig_scenes={report['original_scenes']} "
            f"unit_scenes={report['unit_scenes']} covered={report['covered_words']} "
            f"catalog={report['catalog_scenes']}"
        )


if __name__ == "__main__":
    main()
