# -*- coding: utf-8 -*-
"""Deploy one AI master illustration per unit for 2000 Core Books 1–4.

Original textbook scenes in scenes/bookN/*.jpg and their catalog entries stay
unchanged. Words already covered by those scenes keep the original pictures.
Remaining words of each unit share one master image:

    scenes/bookN/unit/unit_uXX.jpg

Usage:
  python scripts/build_unit_master_scenes.py
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SCENES = ROOT / "scenes"
ASSETS = Path(r"C:\Users\Frank\.cursor\projects\h-Frank-code-2000words\assets")
WIDTH = 1280
HEIGHT = 720

PICK = {
    1: {
        1: "book1_unit01b.jpg",
        2: "book1_unit02b.jpg",
        3: "book1_unit03.jpg",
        4: "book1_unit04.jpg",
        5: "book1_unit05.jpg",
        6: "book1_unit06.jpg",
        7: "book1_unit07b.jpg",
        8: "book1_unit08.jpg",
        9: "book1_unit09.jpg",
        10: "book1_unit10.jpg",
        11: "book1_unit11.jpg",
        12: "book1_unit12.jpg",
        13: "book1_unit13.jpg",
        14: "book1_unit14.jpg",
        15: "book1_unit15.jpg",
        16: "book1_unit16.jpg",
    },
    2: {i: f"book2_unit{i:02d}.jpg" for i in range(1, 17)},
    3: {i: (f"book3_unit{i:02d}b.jpg" if i in (10, 12) else f"book3_unit{i:02d}.jpg") for i in range(1, 17)},
    4: {i: (f"book4_unit{i:02d}b.jpg" if i in (7, 9, 13) else f"book4_unit{i:02d}.jpg") for i in range(1, 17)},
}


def md5_file(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def original_jpg_hashes(book: int) -> dict[str, str]:
    folder = SCENES / f"book{book}"
    return {path.name: md5_file(path) for path in sorted(folder.glob("*.jpg"))}


def is_original_scene(scene: dict) -> bool:
    sid = str(scene.get("id", ""))
    return not sid.startswith(("more_", "unit_"))


def load_vocab(book: int) -> list[dict]:
    path = ROOT / "books" / f"book{book}" / "assets" / "vocab.json"
    return json.loads(path.read_text(encoding="utf-8"))["words"]


def covered_words(scenes: list[dict]) -> set[str]:
    covered: set[str] = set()
    for scene in scenes:
        for word in scene.get("words") or []:
            covered.add(str(word).lower())
    return covered


def unit_theme(vocab: list[dict], unit: int) -> str:
    for item in vocab:
        if int(item["unit"]) == unit:
            return str(item.get("theme") or "")
    return ""


def missing_words(vocab: list[dict], unit: int, covered: set[str]) -> list[str]:
    words: list[str] = []
    seen: set[str] = set()
    for item in vocab:
        if int(item["unit"]) != unit:
            continue
        word = str(item["word"])
        key = word.lower()
        if key in covered or key in seen:
            continue
        seen.add(key)
        words.append(word)
    return words


def load_unit_boxes(book: int) -> dict[str, dict[str, list[int]]]:
    path = SCENES / f"unit_boxes_book{book}.json"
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


def deploy_image(book: int, unit: int) -> Path:
    src = ASSETS / PICK[book][unit]
    if not src.exists():
        raise FileNotFoundError(src)
    image = Image.open(src)
    if image.size != (WIDTH, HEIGHT):
        raise ValueError(f"{src.name} size {image.size}, expected {(WIDTH, HEIGHT)}")
    dest_dir = SCENES / f"book{book}" / "unit"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"unit_u{unit:02d}.jpg"
    shutil.copy2(src, dest)
    return dest


def rebuild_book(book: int) -> dict:
    catalog_path = SCENES / f"book{book}.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    originals = [scene for scene in (catalog.get("scenes") or []) if is_original_scene(scene)]
    vocab = load_vocab(book)
    covered = covered_words(originals)
    unit_boxes = load_unit_boxes(book)
    unit_scenes: list[dict] = []
    missing_total = 0
    for unit in range(1, 17):
        deploy_image(book, unit)
        words = missing_words(vocab, unit, covered)
        missing_total += len(words)
        if not words:
            continue
        theme = unit_theme(vocab, unit)
        title = f"Unit {unit} · {theme} 总图" if theme else f"Unit {unit} 总图"
        scene_id = f"unit_u{unit:02d}"
        scene = {
            "id": scene_id,
            "title": title,
            "units": [unit],
            "image": f"scenes/book{book}/unit/unit_u{unit:02d}.jpg",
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
        unit_scenes.append(scene)
    catalog["width"] = WIDTH
    catalog["height"] = HEIGHT
    catalog["scenes"] = originals + unit_scenes
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "book": book,
        "original_scenes": len(originals),
        "original_words": len(covered),
        "unit_scenes": len(unit_scenes),
        "missing_words": missing_total,
        "catalog_scenes": len(catalog["scenes"]),
    }


def main() -> None:
    before = {book: original_jpg_hashes(book) for book in range(1, 5)}
    reports = [rebuild_book(book) for book in range(1, 5)]
    after = {book: original_jpg_hashes(book) for book in range(1, 5)}
    for book in range(1, 5):
        if before[book] != after[book]:
            raise SystemExit(f"original textbook images changed in book {book}")
        expected = {1: 16, 2: 18, 3: 25, 4: 22}[book]
        if len(after[book]) != expected:
            raise SystemExit(f"book {book} original jpg count {len(after[book])} != {expected}")
    all_words = 0
    for report in reports:
        all_words += report["missing_words"]
        print(
            f"book{report['book']}: orig_scenes={report['original_scenes']} "
            f"orig_words={report['original_words']} unit_scenes={report['unit_scenes']} "
            f"missing={report['missing_words']} catalog={report['catalog_scenes']}"
        )
    print(f"missing_total={all_words}")
    print("original textbook jpg md5 unchanged")


if __name__ == "__main__":
    main()
