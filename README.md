# 2000 Core / 4000 Essential — Desk Study

本地听读：seekable 全书音频 + 字幕段落 + 生词本导出 + 原声裁切。

- **2000 Core English Words**：Books 1–4（每册 16 单元）
- **4000 Essential English Words 2nd Edition**：Books 1–6（每册 30 单元，每单元 20 个目标词）

## 使用

必须用带 **HTTP Range** 的服务（否则点字幕无法跳转，会回到 0:00）：

```powershell
cd H:\Frank\code\2000words
python scripts/serve.py --port 8765
```

右上角先选系列，再选册。

2000 Core（原 URL 不变）：

- 听读：http://127.0.0.1:8765/web/?book=2
- 单词表：http://127.0.0.1:8765/web/words.html?book=2
- 翻卡：http://127.0.0.1:8765/web/cards.html?book=2
- 复习：http://127.0.0.1:8765/web/review.html?book=2
- 生词本：http://127.0.0.1:8765/web/notebook.html?book=2

4000 Essential：

- 听读：http://127.0.0.1:8765/web/?series=4000&book=1
- 单词表：http://127.0.0.1:8765/web/words.html?series=4000&book=1
- 翻卡：http://127.0.0.1:8765/web/cards.html?series=4000&book=1
- 复习：http://127.0.0.1:8765/web/review.html?series=4000&book=1
- 生词本：http://127.0.0.1:8765/web/notebook.html?series=4000&book=1

复习页可混选 2000 Book 1–4 与 4000 Book 1–6，打乱后翻卡；星标筛选仍可用。翻卡页可按单册，也可选当前系列的「全部」；排序可选原序或随机。

> 不要用 `python -m http.server`：它不支持 Range，浏览器无法在大 MP3 里 seek。

2000 资源在 `books/bookN/assets/`；4000 资源在 `books/eew4000/bookN/assets/`。

4000 各册生词本预填全部目标词（`notebooks/eew4000-bookN.json`），听读页按本单元目标词划线。2000 Core 生词本仍是 `notebooks/book1.json` … `book4.json`。4000 暂无场景图，翻卡使用文字回退。

## 2000 Core 新册流水线

```powershell
python scripts/prepare_book.py 2 --zip path\to\book2.zip
python scripts/transcribe_book.py 2
python scripts/extract_vocab.py
python scripts/pack_mac.py
```

Mac 包：`pack/2000words-mac.zip`（四册合一，无分轨）。

## 4000 Essential 流水线

```powershell
python scripts/prepare_eew4000.py --all
python scripts/transcribe_book.py --series 4000 --all --device cuda
python scripts/extract_vocab_eew4000.py
python scripts/build_zh.py --series 4000
python scripts/build_phonetic.py --series 4000
python scripts/build_zh_audio.py --series 4000
python scripts/fill_eew4000_notebooks.py
```

官方词表解析结果在 `4000-essential/wordlists/parsed/`。`python scripts/transcribe_book.py 2` 仍只处理 2000 Core Book 2。

## 生词本 → 原声复习 MP3

1. 打开单词表，点 **加入生词本**（2000 写入 `notebooks/bookN.json`，4000 写入 `notebooks/eew4000-bookN.json`）
2. 也可再 **导出 JSON** 做备份
3. 裁切：

```powershell
python scripts/clip_notebook.py notebooks\book2.json -o output\review.mp3
python scripts/clip_notebook.py notebooks\eew4000-book1.json -o output\review-4000.mp3
```

> 原声裁切，不是 TTS。
