---
name: 2000-core-study
description: >-
  Multi-book study app for 2000 Core English Words 1–4: seekable book audio,
  SRT/passage sync, notebook export, ffmpeg clipping, Mac pack. Use when working
  in 2000words, books/bookN, prepare_book, transcribe_book, pack_mac, or the web player.
---

# 2000 Core Study (Books 1–4)

## Layout

```
2000words/
  books/bookN/
    tracks/                 # local only (not in Mac zip)
    data/track_srt/         # ASR cache
    assets/
      book.seekable.mp3
      book.srt  transcript_segments.json
      track_offsets.json  words.json  audio_config.json
  web/                      # loads ../books/bookN/assets/
  scripts/
    prepare_book.py
    transcribe_book.py
    clip_notebook.py
    pack_mac.py
```

## Audio mode

Mac / pack: `audio_config.json` → `{ "bookAudio": "./book.seekable.mp3", "totalDuration": … }`  
Player resolves via `assetsBase = ../books/bookN/assets/`.

## Pipeline

```bash
python scripts/prepare_book.py 2 --zip path/to/book2.zip
python scripts/transcribe_book.py 2
python scripts/pack_mac.py
```

## Serve (Range required)

```bash
cd <repo-or-pack-root>
python3 scripts/serve.py --port 8765
# http://127.0.0.1:8765/web/?book=2
```

Never use `python -m http.server` — no HTTP Range → MP3 click-seek jumps to 0:00.

## Product rules

1. Passage = headword + definition + example  
2. Card follows playback  
3. `clipStopAt` only on replay  
4. Notebook JSON includes `book` + `sentences[].audio.{start,end}`
   Saved to `notebooks/bookN.json` via `PUT /api/notebook?book=N`  
5. Clip original audio (never TTS)

## Clip

```bash
python3 scripts/clip_notebook.py notebook-book2-….json -o output/review.mp3
```

## Mac zip

One zip: Books 1–4 seekable + web + skill. No Track folders, no Whisper models.
