"""Render a scene-based notebook memory video.

Each scene shows many notebook words on one picture. The video first shows the
full scene, then highlights one word at a time with UK/US IPA and Chinese,
playing the original English clip and then the Chinese gloss.

Usage:
  python scripts/make_review_video.py --book 1 --scene breakfast
  python scripts/make_review_video.py --book 1 -o output/review-book1.mp4
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import clip_notebook as clip  # noqa: E402

VIDEO_W = 1920
VIDEO_H = 1080
FPS = 25
PANEL_H = 196
SCENE_H = VIDEO_H - PANEL_H
SCENE_W = int(round(SCENE_H * 16 / 9))
SCENE_LEFT = (VIDEO_W - SCENE_W) // 2
GOLD = (214, 146, 48)
INK = (42, 32, 24)
CREAM = (255, 248, 238)
MUTED = (96, 78, 62)


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size=size)


FONT_ZH = r"C:\Windows\Fonts\msyh.ttc"
FONT_ZH_BD = r"C:\Windows\Fonts\msyhbd.ttc"
FONT_EN = r"C:\Windows\Fonts\segoeui.ttf"
FONT_EN_BD = r"C:\Windows\Fonts\segoeuib.ttf"


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def notebook_by_word(book: int) -> dict[str, dict]:
    data = load_json(ROOT / "notebooks" / f"book{book}.json")
    out = {}
    for item in data.get("words") or []:
        out[str(item.get("word"))] = item
    return out


def scale_box(box: list[int], src_w: int, src_h: int) -> tuple[int, int, int, int]:
    sx = SCENE_W / src_w
    sy = SCENE_H / src_h
    x1, y1, x2, y2 = box
    return (
        SCENE_LEFT + max(0, int(x1 * sx)),
        max(0, int(y1 * sy)),
        SCENE_LEFT + min(SCENE_W - 1, int(x2 * sx)),
        min(SCENE_H - 1, int(y2 * sy)),
    )


def fit_scene(path: Path) -> Image.Image:
    im = Image.open(path).convert("RGB")
    scene = im.resize((SCENE_W, SCENE_H), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (VIDEO_W, VIDEO_H), CREAM)
    canvas.paste(scene, (SCENE_LEFT, 0))
    return canvas


def text_width(draw: ImageDraw.ImageDraw, text: str, face: ImageFont.FreeTypeFont) -> float:
    return float(draw.textlength(text, font=face))


def draw_ipa_line(draw: ImageDraw.ImageDraw, xy: tuple[int, int], uk: str, us: str) -> None:
    zh_face = font(FONT_ZH, 28)
    en_face = font(FONT_EN, 28)
    x, y = xy
    chunks: list[tuple[ImageFont.FreeTypeFont, str]] = []
    if uk:
        chunks.append((zh_face, "英 "))
        chunks.append((en_face, uk))
    if us:
        if chunks:
            chunks.append((en_face, "    "))
        chunks.append((zh_face, "美 "))
        chunks.append((en_face, us))
    for face, text in chunks:
        draw.text((x, y), text, font=face, fill=(*GOLD, 255))
        x += int(text_width(draw, text, face))


def draw_panel(
    base: Image.Image,
    lines: list[tuple[str, ImageFont.FreeTypeFont, tuple[int, int, int]]],
    ipa: tuple[str, str] | None = None,
) -> None:
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    top = VIDEO_H - PANEL_H
    draw.rectangle((0, top, VIDEO_W, VIDEO_H), fill=(255, 248, 238, 255))
    draw.rectangle((0, top, VIDEO_W, top + 4), fill=(*GOLD, 255))
    y = top + 16
    for index, (text, face, color) in enumerate(lines):
        if ipa is not None and index == 2:
            draw_ipa_line(draw, (48, y), ipa[0], ipa[1])
        else:
            draw.text((48, y), text, font=face, fill=(*color, 255))
        y += int(face.size * 1.16)
    base.paste(Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB"))


def render_overview(scene_img: Image.Image, title: str, count: int, index: int, total: int) -> Image.Image:
    frame = scene_img.copy()
    draw_panel(
        frame,
        [
            (f"场景 {index}/{total}  ·  {title}", font(FONT_ZH_BD, 36), INK),
            (f"先看整幅图，这一场有 {count} 个生词", font(FONT_ZH, 28), MUTED),
            ("接下来会逐个标出单词，并播放英文和中文", font(FONT_ZH, 26), MUTED),
        ],
    )
    return frame


def render_word(
    scene_img: Image.Image,
    box: tuple[int, int, int, int] | None,
    item: dict,
    scene_title: str,
    word_index: int,
    word_count: int,
) -> Image.Image:
    if box:
        dim = Image.blend(scene_img, Image.new("RGB", scene_img.size, (36, 28, 22)), 0.42)
        x1, y1, x2, y2 = box
        dim.paste(scene_img.crop((x1, y1, x2, y2)), (x1, y1))
        frame = dim
        draw = ImageDraw.Draw(frame)
        draw.rounded_rectangle((x1, y1, x2, y2), radius=18, outline=GOLD, width=6)
    else:
        frame = scene_img.copy()

    uk = item.get("phoneticUK") or ""
    us = item.get("phoneticUS") or item.get("phonetic") or ""
    zh = item.get("zh") or ""
    draw_panel(
        frame,
        [
            (f"{scene_title}  ·  {word_index}/{word_count}", font(FONT_ZH, 24), MUTED),
            (str(item.get("word") or ""), font(FONT_EN_BD, 46), INK),
            ("ipa", font(FONT_EN, 28), GOLD),
            (zh, font(FONT_ZH_BD, 34), INK),
        ],
        ipa=(uk, us),
    )
    return frame


def render_recap(scene_img: Image.Image, title: str, words: list[str]) -> Image.Image:
    frame = scene_img.copy()
    joined = "   ".join(words)
    draw_panel(
        frame,
        [
            (f"{title}  ·  回顾", font(FONT_ZH_BD, 34), INK),
            (joined, font(FONT_EN_BD, 30), INK),
            ("这一场看完了，进入下一场", font(FONT_ZH, 26), MUTED),
        ],
    )
    return frame


def save_frame(im: Image.Image, path: Path) -> None:
    im.save(path, quality=92)


def encode_still(ffmpeg: str, image: Path, audio: Path, dest: Path) -> None:
    duration = clip.probe_duration(audio)
    if duration <= 0:
        raise SystemExit(f"bad audio duration: {audio}")
    clip.run(
        [
            ffmpeg,
            "-y",
            "-loop",
            "1",
            "-framerate",
            str(FPS),
            "-i",
            str(image),
            "-i",
            str(audio),
            "-t",
            f"{duration:.3f}",
            "-c:v",
            "libx264",
            "-tune",
            "stillimage",
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(FPS),
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-shortest",
            "-movflags",
            "+faststart",
            str(dest),
        ]
    )


def concat_audio(ffmpeg: str, parts: list[Path], dest: Path) -> None:
    lst = dest.with_suffix(".txt")
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    clip.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(lst),
            "-ar",
            "44100",
            "-ac",
            "2",
            "-c:a",
            "libmp3lame",
            "-q:a",
            "4",
            str(dest),
        ]
    )


def zh_path_for(book_audio: Path, item: dict) -> Path | None:
    rel = item.get("zhAudio") or ""
    if not rel:
        return None
    rel = rel[2:] if rel.startswith("./") else rel
    path = book_audio.parent / rel
    return path if path.exists() else None


def build_word_audio(
    ffmpeg: str,
    item: dict,
    book_audio: Path,
    scale: float,
    tracks_dir: Path | None,
    tracks: dict,
    tmp: Path,
    stem: str,
) -> Path:
    audio = item.get("audio") or {}
    start = float(audio["start"])
    end = float(audio["end"])
    src, media_start, media_end = clip.resolve_source(
        item, start, end, book_audio, scale, tracks_dir, tracks
    )
    en = tmp / f"{stem}_en.mp3"
    clip.encode_slice(ffmpeg, src, media_start, media_end, en)
    parts = [en]
    gap = tmp / f"{stem}_gap.mp3"
    clip.encode_gap(ffmpeg, 0.28, gap)
    parts.append(gap)
    zh = zh_path_for(book_audio, item)
    if zh is not None:
        zh_clip = tmp / f"{stem}_zh.mp3"
        clip.encode_file(ffmpeg, zh, zh_clip)
        parts.append(zh_clip)
    else:
        print(f"missing Chinese audio for {item.get('word')}", flush=True)
    tail = tmp / f"{stem}_tail.mp3"
    clip.encode_gap(ffmpeg, 0.45, tail)
    parts.append(tail)
    out = tmp / f"{stem}.mp3"
    concat_audio(ffmpeg, parts, out)
    return out


def render_scene(
    book: int,
    scene: dict,
    scene_index: int,
    scene_total: int,
    words: dict[str, dict],
    book_audio: Path,
    scale: float,
    tracks_dir: Path | None,
    tracks: dict,
    ffmpeg: str,
    tmp: Path,
    src_w: int,
    src_h: int,
) -> list[Path]:
    image_path = ROOT / scene["image"]
    if not image_path.exists():
        raise SystemExit(f"missing scene image: {image_path}")
    boxes = scene.get("boxes") or {}
    missing_boxes = [w for w in scene["words"] if w not in boxes]
    if missing_boxes:
        raise SystemExit(f"scene {scene['id']} missing boxes: {', '.join(missing_boxes)}")

    scene_img = fit_scene(image_path)
    title = scene.get("title") or scene["id"]
    segments: list[Path] = []

    overview = tmp / f"{scene['id']}_overview.jpg"
    save_frame(render_overview(scene_img, title, len(scene["words"]), scene_index, scene_total), overview)
    overview_audio = tmp / f"{scene['id']}_overview.mp3"
    clip.encode_gap(ffmpeg, 2.6, overview_audio)
    overview_mp4 = tmp / f"{scene['id']}_overview.mp4"
    encode_still(ffmpeg, overview, overview_audio, overview_mp4)
    segments.append(overview_mp4)

    count = len(scene["words"])
    for i, word in enumerate(scene["words"], 1):
        item = words.get(word)
        if not item:
            raise SystemExit(f"notebook missing word: {word}")
        box = scale_box(boxes[word], src_w, src_h)
        frame = tmp / f"{scene['id']}_{i:02d}.jpg"
        save_frame(render_word(scene_img, box, item, title, i, count), frame)
        audio = build_word_audio(
            ffmpeg, item, book_audio, scale, tracks_dir, tracks, tmp, f"{scene['id']}_{i:02d}"
        )
        mp4 = tmp / f"{scene['id']}_{i:02d}.mp4"
        print(f"scene {scene['id']} word {i}/{count}: {word}", flush=True)
        encode_still(ffmpeg, frame, audio, mp4)
        segments.append(mp4)

    recap = tmp / f"{scene['id']}_recap.jpg"
    save_frame(render_recap(scene_img, title, scene["words"]), recap)
    recap_audio = tmp / f"{scene['id']}_recap.mp3"
    clip.encode_gap(ffmpeg, 3.0, recap_audio)
    recap_mp4 = tmp / f"{scene['id']}_recap.mp4"
    encode_still(ffmpeg, recap, recap_audio, recap_mp4)
    segments.append(recap_mp4)
    return segments


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", type=int, default=1)
    ap.add_argument("--scene", default=None, help="render only this scene id")
    ap.add_argument("-o", "--output", type=Path, default=None)
    args = ap.parse_args()

    catalog = load_json(ROOT / "scenes" / f"book{args.book}.json")
    scenes = catalog.get("scenes") or []
    if args.scene:
        scenes = [s for s in scenes if s.get("id") == args.scene]
        if not scenes:
            raise SystemExit(f"unknown scene: {args.scene}")

    words = notebook_by_word(args.book)
    book_audio = clip.resolve_book(args.book)
    scale = clip.content_to_media_scale(book_audio)
    tracks_dir, tracks = clip.load_tracks(book_audio)
    ffmpeg = clip.find_ffmpeg()

    output = args.output
    if output is None:
        name = f"review-book{args.book}-{args.scene}.mp4" if args.scene else f"review-book{args.book}.mp4"
        output = ROOT / "output" / name
    output.parent.mkdir(parents=True, exist_ok=True)

    src_w = int(catalog.get("width") or 1280)
    src_h = int(catalog.get("height") or 720)
    all_segments: list[Path] = []
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        total = len(scenes)
        for idx, scene in enumerate(scenes, 1):
            all_segments.extend(
                render_scene(
                    args.book,
                    scene,
                    idx,
                    total,
                    words,
                    book_audio,
                    scale,
                    tracks_dir,
                    tracks,
                    ffmpeg,
                    tmp,
                    src_w,
                    src_h,
                )
            )
        lst = tmp / "concat.txt"
        lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in all_segments), encoding="utf-8")
        clip.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(lst),
                "-c",
                "copy",
                str(output),
            ]
        )
    print(f"wrote {output}", flush=True)


if __name__ == "__main__":
    main()
