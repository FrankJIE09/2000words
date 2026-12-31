"""Generate 4000 Essential scene boards and catalogs for flip cards.

Each unit's 20 target words are grouped into five 2x2 scene boards.
Every word gets its own illustrated panel, so the highlight box is exact.

Usage:
  python scripts/build_eew4000_scenes.py --all
  python scripts/build_eew4000_scenes.py --book 1 --limit 8
  python scripts/build_eew4000_scenes.py --catalog-only --all
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENES = ROOT / "scenes"
WIDTH = 1280
HEIGHT = 720
PANEL_W = 640
PANEL_H = 360
GUTTER = 8
WORDS_PER_SCENE = 4
MODEL_ID = os.environ.get("EEW_SCENE_MODEL", "stabilityai/sdxl-turbo")

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", str(Path(r"H:\Frank\hf-cache")))
os.environ.setdefault("HUGGINGFACE_HUB_CACHE", str(Path(r"H:\Frank\hf-cache") / "hub"))


def load_vocab(book: int) -> list[dict]:
    path = ROOT / "books" / "eew4000" / f"book{book}" / "assets" / "vocab.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data["words"])


def scene_groups(words: list[dict]) -> list[dict]:
    by_unit: dict[int, list[dict]] = {}
    for item in words:
        by_unit.setdefault(int(item["unit"]), []).append(item)
    groups = []
    for unit in sorted(by_unit):
        unit_words = by_unit[unit]
        for idx in range(0, len(unit_words), WORDS_PER_SCENE):
            chunk = unit_words[idx : idx + WORDS_PER_SCENE]
            slot = idx // WORDS_PER_SCENE + 1
            groups.append(
                {
                    "id": f"u{unit:02d}s{slot}",
                    "unit": unit,
                    "slot": slot,
                    "items": chunk,
                }
            )
    return groups


def panel_box(index: int) -> list[int]:
    col = index % 2
    row = index // 2
    x0 = col * PANEL_W + GUTTER
    y0 = row * PANEL_H + GUTTER
    x1 = (col + 1) * PANEL_W - GUTTER
    y1 = (row + 1) * PANEL_H - GUTTER
    return [x0, y0, x1, y1]


def panel_path(book: int, word_id: str) -> Path:
    return SCENES / f"eew4000-book{book}" / "panels" / f"{word_id}.jpg"


def scene_path(book: int, scene_id: str) -> Path:
    return SCENES / f"eew4000-book{book}" / f"{scene_id}.jpg"


def catalog_path(book: int) -> Path:
    return SCENES / f"eew4000-book{book}.json"


def seed_for(word_id: str) -> int:
    digest = hashlib.sha256(word_id.encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def prompt_for(item: dict) -> str:
    word = item["word"]
    desc = (item.get("description") or "").strip()
    example = (item.get("example") or "").strip()
    zh = (item.get("zh") or "").strip()
    meaning = desc or zh or word
    extra = f" Scene: {example}" if example else ""
    prompt = (
        "Warm children's textbook illustration, painterly, one clear subject, "
        "family-friendly, gentle, no text, no letters, no watermark. "
        f"Meaning of '{word}'"
        + (f"/{zh}" if zh else "")
        + f": {meaning}.{extra}"
    )
    return prompt[:300]


def load_pipeline():
    import torch
    from diffusers import AutoPipelineForText2Image

    dtype = torch.float16 if torch.cuda.is_available() else torch.float32
    pipe = AutoPipelineForText2Image.from_pretrained(
        MODEL_ID,
        torch_dtype=dtype,
        variant="fp16" if dtype == torch.float16 else None,
    )
    device = "cuda" if torch.cuda.is_available() else "cpu"
    pipe.to(device)
    pipe.set_progress_bar_config(disable=True)
    return pipe, device


def generate_panel(pipe, device: str, item: dict, dest: Path) -> None:
    import torch
    from PIL import Image

    dest.parent.mkdir(parents=True, exist_ok=True)
    generator = torch.Generator(device=device).manual_seed(seed_for(item["id"]))
    image = pipe(
        prompt=prompt_for(item),
        num_inference_steps=4,
        guidance_scale=0.0,
        width=768,
        height=512,
        generator=generator,
    ).images[0]
    image = image.convert("RGB")
    src_w, src_h = image.size
    target_ratio = PANEL_W / PANEL_H
    src_ratio = src_w / src_h
    if src_ratio > target_ratio:
        new_w = int(src_h * target_ratio)
        left = (src_w - new_w) // 2
        image = image.crop((left, 0, left + new_w, src_h))
    else:
        new_h = int(src_w / target_ratio)
        top = (src_h - new_h) // 2
        image = image.crop((0, top, src_w, top + new_h))
    image = image.resize((PANEL_W, PANEL_H), Image.Resampling.LANCZOS)
    image.save(dest, "JPEG", quality=88, optimize=True)


def stitch_scene(book: int, group: dict) -> Path:
    from PIL import Image

    canvas = Image.new("RGB", (WIDTH, HEIGHT), (28, 36, 32))
    for i, item in enumerate(group["items"]):
        src = panel_path(book, item["id"])
        if not src.exists():
            raise FileNotFoundError(src)
        panel = Image.open(src).convert("RGB").resize((PANEL_W, PANEL_H), Image.Resampling.LANCZOS)
        col = i % 2
        row = i // 2
        canvas.paste(panel, (col * PANEL_W, row * PANEL_H))
    dest = scene_path(book, group["id"])
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dest, "JPEG", quality=88, optimize=True)
    return dest


def scene_title(group: dict) -> str:
    glosses = [str(item.get("zh") or item["word"]) for item in group["items"]]
    return f"Unit {group['unit']} · " + " / ".join(glosses)


def load_existing_catalog(book: int) -> dict:
    path = catalog_path(book)
    if not path.exists():
        return {"scenes": []}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"scenes": []}


def scene_image_exists(scene: dict) -> bool:
    rel = str(scene.get("image") or "").replace("\\", "/")
    if not rel:
        return False
    path = ROOT / rel
    return path.exists() and path.stat().st_size > 1000


def covered_words(scenes: list[dict]) -> set[str]:
    words: set[str] = set()
    for scene in scenes:
        for word in scene.get("words") or []:
            words.add(str(word).lower())
    return words


def write_catalog(book: int) -> dict:
    words = load_vocab(book)
    groups = scene_groups(words)
    existing = load_existing_catalog(book)
    kept = [scene for scene in existing.get("scenes") or [] if scene_image_exists(scene)]
    kept_ids = {str(scene.get("id")) for scene in kept}
    covered = covered_words(kept)
    missing = []
    for group in groups:
        image = scene_path(book, group["id"])
        scene_words = [item["word"] for item in group["items"]]
        already = [word for word in scene_words if word.lower() in covered]
        if already and len(already) == len(scene_words):
            continue
        if not image.exists():
            if not already:
                missing.append(group["id"])
            continue
        if group["id"] in kept_ids:
            continue
        boxes = {item["word"]: panel_box(i) for i, item in enumerate(group["items"])}
        kept.append(
            {
                "id": group["id"],
                "title": scene_title(group),
                "units": [group["unit"]],
                "image": f"scenes/eew4000-book{book}/{group['id']}.jpg",
                "words": scene_words,
                "boxes": boxes,
            }
        )
        for word in scene_words:
            covered.add(word.lower())
    catalog = {
        "series": "4000",
        "book": book,
        "title": f"4000 Essential English Words {book}",
        "width": WIDTH,
        "height": HEIGHT,
        "count": len(covered),
        "scenes": kept,
    }
    catalog_path(book).write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return {
        "book": book,
        "scenes": len(kept),
        "words": len(covered),
        "missingScenes": missing,
        "expected": len(words),
    }


def process_book(book: int, pipe, device: str, limit: int | None, catalog_only: bool) -> dict:
    words = load_vocab(book)
    groups = scene_groups(words)
    already = covered_words(
        [scene for scene in load_existing_catalog(book).get("scenes") or [] if scene_image_exists(scene)]
    )
    made = 0
    skipped = 0
    for group in groups:
        group_words = [item["word"].lower() for item in group["items"]]
        if all(word in already for word in group_words):
            skipped += len(group["items"])
            continue
        for item in group["items"]:
            if item["word"].lower() in already:
                skipped += 1
                continue
            dest = panel_path(book, item["id"])
            if dest.exists() and dest.stat().st_size > 1000:
                skipped += 1
                continue
            if catalog_only:
                continue
            if limit is not None and made >= limit:
                break
            print(f"book {book} {item['id']} {item['word']}", flush=True)
            generate_panel(pipe, device, item, dest)
            made += 1
        if limit is not None and made >= limit and not catalog_only:
            break
        needed = [item for item in group["items"] if item["word"].lower() not in already]
        if needed and all(panel_path(book, item["id"]).exists() for item in group["items"]):
            stitch_scene(book, group)
            write_catalog(book)
    summary = write_catalog(book)
    summary["generated"] = made
    summary["skipped"] = skipped
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    return summary


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", type=int, choices=range(1, 7))
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--limit", type=int, default=None, help="max new panels to generate")
    ap.add_argument("--catalog-only", action="store_true")
    return ap.parse_args()


def main() -> None:
    args = parse_args()
    books = list(range(1, 7)) if args.all or not args.book else [args.book]
    pipe = device = None
    if not args.catalog_only:
        pipe, device = load_pipeline()
        print(f"pipeline ready on {device}", flush=True)
    reports = []
    remaining = args.limit
    for book in books:
        book_limit = remaining
        report = process_book(book, pipe, device or "cpu", book_limit, args.catalog_only)
        reports.append(report)
        if remaining is not None:
            remaining -= report["generated"]
            if remaining <= 0:
                break
    incomplete = [r for r in reports if r["words"] < r["expected"]]
    if incomplete and not args.limit:
        print("incomplete:", json.dumps(incomplete, ensure_ascii=False), flush=True)
        sys.exit(2)


if __name__ == "__main__":
    main()
