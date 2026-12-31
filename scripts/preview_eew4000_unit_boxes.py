# -*- coding: utf-8 -*-
"""Draw labeled highlight boxes onto 4000 unit master images for visual QA."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(r"C:\Users\Frank\.cursor\projects\h-Frank-code-2000words\assets\boxpreview")


def load_boxes(book: int) -> dict[str, dict[str, list[int]]]:
    path = ROOT / "scenes" / f"eew4000_unit_boxes_book{book}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def preview_unit(book: int, unit: int, boxes: dict[str, list[int]]) -> Path:
    src = ROOT / "scenes" / f"eew4000-book{book}" / "unit" / f"unit_u{unit:02d}.jpg"
    image = Image.open(src).convert("RGB")
    draw = ImageDraw.Draw(image, "RGBA")
    try:
        font = ImageFont.truetype("arial.ttf", 16)
    except OSError:
        font = ImageFont.load_default()
    colors = [
        (224, 164, 90, 255),
        (90, 200, 255, 255),
        (120, 220, 120, 255),
        (255, 120, 160, 255),
        (200, 140, 255, 255),
    ]
    for index, (word, box) in enumerate(boxes.items()):
        x0, y0, x1, y1 = box
        color = colors[index % len(colors)]
        draw.rectangle([x0, y0, x1, y1], outline=color, width=3)
        draw.rectangle([x0, max(0, y0 - 18), x0 + 8 * len(word) + 8, y0], fill=color)
        draw.text((x0 + 3, max(0, y0 - 17)), word, fill=(20, 20, 20, 255), font=font)
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"eew4000_b{book}_u{unit:02d}.jpg"
    image.save(dest, quality=85)
    return dest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--book", type=int, required=True)
    parser.add_argument("--unit", type=int, default=0)
    args = parser.parse_args()
    data = load_boxes(args.book)
    units = [args.unit] if args.unit else range(1, 31)
    for unit in units:
        scene_id = f"unit_u{unit:02d}"
        boxes = data.get(scene_id)
        if not boxes:
            continue
        dest = preview_unit(args.book, unit, boxes)
        print(dest)


if __name__ == "__main__":
    main()
