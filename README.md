# 2000 Core — Desk Study

Books 1–4 本地听读：seekable 全书音频 + 字幕段落 + 生词本导出 + 原声裁切。

## 使用

必须用带 **HTTP Range** 的服务（否则点字幕无法跳转，会回到 0:00）：

```powershell
cd H:\Frank\code\2000words
python scripts/serve.py --port 8765
```

打开 http://127.0.0.1:8765/web/ （右上角切换 Book 1–4）

> 不要用 `python -m http.server`：它不支持 Range，浏览器无法在大 MP3 里 seek。

资源在 `books/bookN/assets/`（`book.seekable.mp3`、字幕、offsets）。

## 新册流水线

```powershell
python scripts/prepare_book.py 2 --zip path\to\book2.zip
python scripts/transcribe_book.py 2
python scripts/pack_mac.py
```

Mac 包：`pack/2000words-mac.zip`（四册合一，无分轨）。

## 生词本 → 原声复习 MP3

1. 选中整段 → **加入生词本**（写入仓库 `notebooks/bookN.json`）
2. 也可再 **导出 JSON** 做备份
3. 裁切：

```powershell
python scripts/clip_notebook.py notebooks\book2.json -o output\review.mp3
```

> 原声裁切，不是 TTS。
