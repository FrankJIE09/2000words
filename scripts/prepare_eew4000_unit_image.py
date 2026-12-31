# -*- coding: utf-8 -*-
"""Resize a generated 4000 unit master to 1280x720 and save it into scenes."""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
WIDTH = 1280
HEIGHT = 720


def fit_cover(image: Image.Image) -> Image.Image:
    image = image.convert("RGB")
    src_w, src_h = image.size
    target_ratio = WIDTH / HEIGHT
    src_ratio = src_w / src_h
    if src_ratio > target_ratio:
        new_w = int(src_h * target_ratio)
        left = (src_w - new_w) // 2
        image = image.crop((left, 0, left + new_w, src_h))
    elif src_ratio < target_ratio:
        new_h = int(src_w / target_ratio)
        top = (src_h - new_h) // 2
        image = image.crop((0, top, src_w, top + new_h))
    return image.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", required=True)
    parser.add_argument("--book", type=int, required=True)
    parser.add_argument("--unit", type=int, required=True)
    args = parser.parse_args()
    src = Path(args.src)
    dest_dir = ROOT / "scenes" / f"eew4000-book{args.book}" / "unit"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"unit_u{args.unit:02d}.jpg"
    fit_cover(Image.open(src)).save(dest, "JPEG", quality=90, optimize=True)
    print(dest, Image.open(dest).size)


if __name__ == "__main__":
    main()
