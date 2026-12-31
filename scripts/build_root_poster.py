"""Composite a labeled word-root poster from panel images.

Usage:
  python scripts/build_root_poster.py fuse
  python scripts/build_root_poster.py ius
  python scripts/build_root_poster.py credere
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONT_REG = Path(r"C:\Windows\Fonts\msyh.ttc")
FONT_BOLD = Path(r"C:\Windows\Fonts\msyhbd.ttc")
FONT_IPA = Path(r"C:\Windows\Fonts\segoeui.ttf")


def font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size=size, index=0)


def load_board(root_id: str) -> dict:
    series = json.loads((ROOT / "roots" / "series.json").read_text(encoding="utf-8"))
    for board in series.get("boards") or []:
        if board.get("id") == root_id:
            return board
    raise SystemExit(f"missing root board: {root_id}")


def paste_cover(canvas: Image.Image, src: Image.Image, box: tuple[int, int, int, int]) -> None:
    x0, y0, x1, y1 = box
    tw, th = x1 - x0, y1 - y0
    img = src.convert("RGB")
    scale = max(tw / img.width, th / img.height)
    nw, nh = max(1, int(img.width * scale)), max(1, int(img.height * scale))
    img = img.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - tw) // 2
    top = (nh - th) // 2
    canvas.paste(img.crop((left, top, left + tw, top + th)), (x0, y0))


def build(root_id: str) -> Path:
    board = load_board(root_id)
    words = board["words"]
    rows = max(1, (len(words) + 2) // 3)
    width = 1800
    margin = 36
    gap = 18
    cols = 3
    top = 192
    label_h = 92
    grid_w = width - margin * 2
    cell_w = (grid_w - gap * (cols - 1)) // cols
    img_h = cell_w
    cell_h = img_h + label_h
    rhyme_lines = board.get("rhyme") or []
    footer_h = 22 + 48 + 34 * max(1, len(rhyme_lines)) + 44
    height = top + rows * (cell_h + gap) + footer_h
    canvas = Image.new("RGB", (width, height), "#f4ead8")
    draw = ImageDraw.Draw(canvas)

    title_f = font(FONT_BOLD, 64)
    sub_f = font(FONT_REG, 28)
    word_f = font(FONT_BOLD, 30)
    ipa_f = font(FONT_IPA, 26)
    meta_f = font(FONT_REG, 22)
    rhyme_f = font(FONT_REG, 24)

    draw.rectangle((0, 0, width, 168), fill="#2b3a32")
    draw.text((48, 28), board["title"], font=title_f, fill="#f4ead8")
    draw.text((48, 108), board["subtitle"], font=sub_f, fill="#e0a45a")

    for i, item in enumerate(words):
        r, c = divmod(i, cols)
        x = margin + c * (cell_w + gap)
        y = top + r * (cell_h + gap)
        src = Image.open(ROOT / item["image"])
        paste_cover(canvas, src, (x, y, x + cell_w, y + img_h))
        draw.rectangle((x, y + img_h, x + cell_w, y + cell_h), fill="#fffaf1")
        draw.rectangle((x, y, x + cell_w, y + cell_h), outline="#c9b79a", width=2)
        word = item["word"]
        draw.text((x + 14, y + img_h + 10), word, font=word_f, fill="#2b3a32")
        if item.get("ipa"):
            word_w = draw.textlength(word, font=word_f)
            draw.text((x + 22 + word_w, y + img_h + 14), item["ipa"], font=ipa_f, fill="#2b3a32")
        gloss = item.get("gloss") or ""
        prefix = item.get("prefix") or ""
        meta = f"{prefix}  {gloss}".strip() if prefix else gloss
        draw.text((x + 14, y + img_h + 50), meta, font=meta_f, fill="#6a5a46")

    footer_top = top + rows * (cell_h + gap) + 8
    draw.rounded_rectangle((margin, footer_top, width - margin, height - 36), radius=18, fill="#2b3a32")
    y = footer_top + 22
    draw.text((margin + 28, y), "词根联想", font=word_f, fill="#e0a45a")
    y += 48
    for line in board.get("rhyme") or []:
        draw.text((margin + 28, y), line, font=rhyme_f, fill="#f4ead8")
        y += 34

    out = ROOT / "roots" / root_id / "poster.jpg"
    canvas.save(out, quality=90, optimize=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("root_id", nargs="?", default="fuse")
    args = ap.parse_args()
    path = build(args.root_id)
    print(path)


if __name__ == "__main__":
    main()
