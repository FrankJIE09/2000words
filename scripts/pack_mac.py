"""
Build a single Mac zip with Books 1–4 (seekable audio + subtitles + web).

Usage:
  python scripts/pack_mac.py
  python scripts/pack_mac.py -o pack/2000words-mac.zip
"""
from __future__ import annotations

import argparse
import json
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def must_exist(path: Path) -> Path:
    if not path.exists() or path.stat().st_size < 1000:
        raise SystemExit(f"missing or too small: {path}")
    return path


def copy_book_assets(book: int, dest_assets: Path) -> None:
    src = ROOT / "books" / f"book{book}" / "assets"
    dest_assets.mkdir(parents=True, exist_ok=True)
    for name in (
        "book.seekable.mp3",
        "book.srt",
        "transcript_segments.json",
        "track_offsets.json",
        "words.json",
        "audio_config.json",
    ):
        s = src / name
        if name == "book.seekable.mp3":
            must_exist(s)
        if not s.exists():
            if name == "words.json":
                (dest_assets / name).write_text(
                    json.dumps({"book": book, "words": []}, indent=2),
                    encoding="utf-8",
                )
                continue
            if name in ("book.srt", "transcript_segments.json"):
                raise SystemExit(f"book{book} missing {name} — wait for ASR")
            raise SystemExit(f"book{book} missing {name}")
        shutil.copy2(s, dest_assets / name)

    # Normalize audio_config for pack (always bookAudio relative)
    offsets = json.loads((dest_assets / "track_offsets.json").read_text(encoding="utf-8"))
    total = offsets[-1]["end"]
    src_cfg = {}
    src_cfg_path = ROOT / "books" / f"book{book}" / "assets" / "audio_config.json"
    if src_cfg_path.exists():
        try:
            src_cfg = json.loads(src_cfg_path.read_text(encoding="utf-8"))
        except Exception:
            src_cfg = {}
    media = src_cfg.get("mediaDuration")
    cfg = {
        "book": book,
        "title": f"2000 Core English Words {book}",
        "bookAudio": "./book.seekable.mp3",
        "totalDuration": total,
    }
    if isinstance(media, (int, float)) and media > 1:
        cfg["mediaDuration"] = media
    (dest_assets / "audio_config.json").write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--output", type=Path, default=ROOT / "pack" / "2000words-mac.zip")
    args = ap.parse_args()

    staging = ROOT / "pack" / "_mac_staging"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)

    # web shell
    web = staging / "web"
    web.mkdir()
    for name in ("index.html", "app.js", "styles.css"):
        shutil.copy2(ROOT / "web" / name, web / name)

    # books 1-4 assets only
    for n in (1, 2, 3, 4):
        copy_book_assets(n, staging / "books" / f"book{n}" / "assets")

    notebooks = staging / "notebooks"
    notebooks.mkdir()
    for n in (1, 2, 3, 4):
        src = ROOT / "notebooks" / f"book{n}.json"
        dest = notebooks / f"book{n}.json"
        if src.exists():
            shutil.copy2(src, dest)
        else:
            dest.write_text(
                json.dumps(
                    {"book": n, "type": "passages", "updatedAt": None, "count": 0, "sentences": []},
                    ensure_ascii=False,
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )

    # clip + range server + skill + docs
    scripts = staging / "scripts"
    scripts.mkdir()
    for name in ("clip_notebook.py", "serve.py"):
        src = ROOT / "scripts" / name
        if src.exists():
            shutil.copy2(src, scripts / name)
    skill_src = ROOT / ".cursor" / "skills" / "2000-core-study" / "SKILL.md"
    skill_dst = staging / ".cursor" / "skills" / "2000-core-study"
    skill_dst.mkdir(parents=True)
    if skill_src.exists():
        shutil.copy2(skill_src, skill_dst / "SKILL.md")
    (staging / "output").mkdir()

    pack_md = """# 2000 Core Books 1–4 (Mac)

四册合一：播放用 `books/bookN/assets/book.seekable.mp3`，无分轨。

## 启动（必须用 Range 服务）

```bash
cd 本目录
python3 scripts/serve.py --port 8765
# 打开 http://127.0.0.1:8765/web/
```

右上角切换 Book 1–4。

> 不要用 `python3 -m http.server`：不支持 HTTP Range，点字幕会跳回 0:00。

## 生词本裁切
```bash
brew install ffmpeg
python3 scripts/clip_notebook.py notebooks/book2.json -o output/review.mp3
```
JSON 内含 `book` 字段时会自动选对应音频。
"""
    (staging / "PACK.md").write_text(pack_md, encoding="utf-8")
    if (ROOT / "README.md").exists():
        shutil.copy2(ROOT / "README.md", staging / "README.md")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        args.output.unlink()
    with zipfile.ZipFile(args.output, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in staging.rglob("*"):
            if path.is_file():
                zf.write(path, path.relative_to(staging).as_posix())

    # keep unpacked copy for inspection
    final_dir = ROOT / "pack" / "2000words-mac"
    if final_dir.exists():
        shutil.rmtree(final_dir)
    staging.rename(final_dir)

    mb = args.output.stat().st_size / (1024 * 1024)
    print(f"Wrote {args.output} ({mb:.1f} MB)")
    print(f"Unpacked: {final_dir}")


if __name__ == "__main__":
    main()
