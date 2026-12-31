---
name: 2000-core-study
description: >-
  Multi-book study app for 2000 Core English Words 1–4 and 4000 Essential
  English Words 1–6: seekable book audio, SRT/passage sync, notebook export,
  ffmpeg clipping, Mac pack. Use when working in 2000words, books/bookN,
  books/eew4000, prepare_book, prepare_eew4000, transcribe_book, pack_mac,
  or the web player.
---

# 2000 Core Study (Books 1–4) and 4000 Essential (Books 1–6)

## Layout

```
2000words/
  books/bookN/              # 2000 Core Books 1–4
    tracks/                 # local only (not in Mac zip)
    data/track_srt/         # ASR cache
    assets/
      book.seekable.mp3
      book.srt  transcript_segments.json
      track_offsets.json  words.json  vocab.json  audio_config.json
  books/eew4000/bookN/      # 4000 Essential Books 1–6 (same asset layout)
  web/                      # index.html listen; words.html vocab; notebook.html notebook; cards.html flip cards; review.html mixed-book review; roots.html word-root series
  roots/                    # word-root series: series.json + roots/{id}/ poster and panels
  notebooks/bookN.json      # 2000 Core notebooks
  notebooks/eew4000-bookN.json  # 4000 Essential notebooks (all target words prefilled)
  stars/bookN.json          # 2000 per-word stars 0–2
  stars/eew4000-bookN.json  # 4000 stars
  hints/bookN.json          # 2000 per-word memory hints (Markdown)
  hints/eew4000-bookN.json  # 4000 hints
  scenes/bookN.json         # scene images + word highlight boxes for 2000 Books 1–4
  scenes/bookN/unit/        # one AI master illustration per unit for leftover 2000 words
  scenes/eew4000-bookN.json # 4000 Essential scene catalogs (images in scenes/eew4000-bookN/)
  scenes/eew4000-book2.json # Book 2 OLD unit-master catalog (30 unit scenes × 20 words; keep intact, read-only)
  scenes/eew4000-book2-new.json # Book 2 NEW per-word catalog (600 one-word scenes, width 1024, height 576; images in scenes/eew4000-book2-new/)
  scripts/
    prepare_book.py
    prepare_eew4000.py
    transcribe_book.py
    extract_vocab_eew4000.py
    fill_eew4000_notebooks.py
    clip_notebook.py
    pack_mac.py
```

## Audio mode

Mac / pack: `audio_config.json` → `{ "bookAudio": "./book.seekable.mp3", "totalDuration": … }`  
Player resolves 2000 via `assetsBase = ../books/bookN/assets/` and 4000 via `../books/eew4000/bookN/assets/`.

## Pipeline

```bash
python scripts/prepare_book.py 2 --zip path/to/book2.zip
python scripts/transcribe_book.py 2
python scripts/extract_vocab.py
python scripts/build_zh.py
python scripts/build_phonetic.py
# Wiktionary RP/GA first, Britfone UK + ipa-dict US fallback; --refresh refetches pages
python scripts/build_zh_audio.py
python scripts/pack_mac.py
```

4000 Essential (does not rewrite 2000 assets or notebooks):

```bash
python scripts/prepare_eew4000.py --all
python scripts/transcribe_book.py --series 4000 --all --device cuda
python scripts/extract_vocab_eew4000.py
python scripts/build_zh.py --series 4000
python scripts/build_phonetic.py --series 4000
python scripts/build_zh_audio.py --series 4000
python scripts/fill_eew4000_notebooks.py
```

## Serve (Range required)

```bash
cd <repo-or-pack-root>
python3 scripts/serve.py --port 8765
# 2000 Core (unchanged):
# listen:   http://127.0.0.1:8765/web/?book=2
# words:    http://127.0.0.1:8765/web/words.html?book=2
# notebook: http://127.0.0.1:8765/web/notebook.html?book=2
# cards:    http://127.0.0.1:8765/web/cards.html?book=2
# review:   http://127.0.0.1:8765/web/review.html?books=2000-1,2000-2,4000-4
# roots:    http://127.0.0.1:8765/web/roots.html?root=fuse
# 4000 Essential:
# listen:   http://127.0.0.1:8765/web/?series=4000&book=1
# words:    http://127.0.0.1:8765/web/words.html?series=4000&book=1
# notebook: http://127.0.0.1:8765/web/notebook.html?series=4000&book=1
# cards:    http://127.0.0.1:8765/web/cards.html?series=4000&book=1
# review:   http://127.0.0.1:8765/web/review.html?series=4000&book=1
# roots:    http://127.0.0.1:8765/web/roots.html?root=fuse
# APIs: /api/notebook?book=N  vs  /api/notebook?series=4000&book=N
```

Never use `python -m http.server` — no HTTP Range → MP3 click-seek jumps to 0:00.

## Product rules

1. Passage = headword + definition + example  
2. Card follows playback  
3. `clipStopAt` only on replay  
4. Vocab page (`words.html`) lists unit words + US/UK phonetics + descriptions + one Chinese gloss from `vocab.json`. 4000 Essential `vocab.json` entries keep short `zh` for `zhAudio`, plus `zhFull` (expanded Chinese gloss), `zhSenses` (optional sense list), `nativeView` (母语视角: a concrete native-speaker mental image / felt state, not a translation or collocation list), and `usageNote` (usage tips: collocations, register, confusions). Cards, vocab, review, and global search prefer `zhFull || zh` and show `zhSenses` / `nativeView` / `usageNote` when present.  
5. Notebook stores vocab items: `words[].word/description/zh/zhAudio/audio.{start,end}`
   Saved to `notebooks/bookN.json` via `PUT /api/notebook?book=N`
   4000 notebooks: `notebooks/eew4000-bookN.json` via `PUT /api/notebook?series=4000&book=N`
   4000 notebooks are prefilled with every target word; listen page underlines unit vocab from `words.json`
   Word stars are 0–2 per word, saved to `stars/bookN.json` via `PUT /api/stars?book=N`
   Word memory hints are Markdown text, saved to `hints/bookN.json` via `PUT /api/hints?book=N`. Editing a hint autosaves while typing; 完成 closes the editor, and 取消 restores the text from when editing started.
6. Play original English clip, then the matching `assets/zh/{id}.mp3` Chinese gloss. Do not splice Chinese into `book.seekable.mp3`.
7. Clip original English audio; append the Chinese gloss clip when `zhAudio` exists.
8. Flip-card page (`cards.html`): the book select includes 全部 for the current series, which loads every book in that series into one deck. Sort is 原序 (scene order) or 随机, with 重新打乱 when random. Range is notebook or all unit words. The unit kicker on the front and back of the card shows deck progress for the current filter, such as `100 / 1000`. Cards that share one scene image stay together, in catalog scene order and that scene's word order; leftover words without a scene follow by unit. The front card lists the other current-filter words of the same picture so a click jumps to that card. Card view is either flip (front: scene + highlight, word, UK then US IPA; back: `zh`, description, example, then an editable Markdown memory hint; click the card or 翻卡 to flip) or open (front also shows `zh`, description, example, and the same hint). Space scrolls so the scene image top sits 2px below the top of the viewport; in flip mode, Space flips only after the image is already at that position. Words can be starred 0–2; Ctrl cycles 0→1→2→0. Filters 只看一星 and 只看二星. Arrows change cards and auto-scroll to that same image position. Catalogs are `scenes/bookN.json` (images in `scenes/bookN/`) for 2000 Core and `scenes/eew4000-bookN.json` (images in `scenes/eew4000-bookN/`) for 4000 Essential. Existing 2000 Core scene images stay in `scenes/bookN/*.jpg`. Words that still have no textbook picture share one AI master illustration per unit under `scenes/bookN/unit/unit_uXX.jpg`, without rewriting the original scenes. Rebuild those unit masters in the catalog with `python scripts/build_unit_master_scenes.py`. Books or words without scenes use a text fallback. Generate 4000 scenes with `scripts/build_eew4000_scenes.py` or matching painterly boards. Vocab and notebook pages share the same stars.
4000 Essential Book 2 has two image sets behind one global switch `配图（Book 2）` (options `新图` / `旧图`) shown in the filters area of both `cards.html` and `review.html`. The choice persists in localStorage key `eew4000_image_version` (`new` default, or `old`); `?img=new|old` URL query also overrides it. `新图` loads `scenes/eew4000-book2-new.json` (600 per-word 1024×576 scenes in `scenes/eew4000-book2-new/<vocabId>.jpg`, one word per image, empty `boxes`, no `notes`; caption shows scene title such as `Unit 1 · because`; 同组词 chips still list the current card's unit words in vocab order (matching 旧图's unit-master chips), and there is no standalone `查看单元图` override). `旧图` keeps the untouched `scenes/eew4000-book2.json` unit-master catalog working as before (highlight boxes, notes, standalone card overrides). Switching invalidates the cached `4000-2` scene pack and re-renders in place (same card/flip state, stars/hints/notebook/audio intact); if the new catalog is missing or unreadable the app falls back to the old catalog and notes it in the status line. All other books always use their own unchanged catalogs.
9. Review page (`review.html`): same nav level as flip cards. Pick any mix of 2000 Core Books 1–4 and 4000 Essential Books 1–6, then shuffle those books' words into one deck. Range is notebook or all unit words, plus star filters. The front shows only the word, IPA, and stars — no scene image, so the picture cannot give the answer away. The back shows the scene + highlight, `zh`, description, example, and the memory hint. Space flips; after the back is showing, Space first scrolls so the scene image top sits 2px below the top of the viewport. Audio, scenes, stars, and hints follow the current card's book. The kicker shows the book, unit, and deck progress. The global Book 2 `配图（Book 2）` 新图/旧图 switch is also in the review filters; in mixed-book selection only 4000 Book 2 changes while other books keep their own catalogs.
10. Press Shift alone to stop any playing audio on listen, vocab, notebook, cards, and review pages. Shift plus another key does not stop audio.
11. Word-root series (`roots.html`): separate from 2000/4000 books. Catalog is `roots/series.json`. Each root has a labeled poster and one panel per related word under `roots/{id}/`. A board is not limited to 9 words. The note for each word is the root-to-word association, such as `of- / ob-` 向前出击 → offence, or `de-` 挡开、回击 → defence, not a caption of the picture. Rebuild a poster with `python scripts/build_root_poster.py fuse`, `genus`, `ius`, `fendere`, `stringere`, or `credere`. Boards include fuse / fus- (`fundere` = pour), genus / gen- (`genus` = birth, kind), ius / just- / jur- (`ius` = law, right), fendere / fend- (`fendere` = strike, ward off), stringere / strict- / strain- (`stringere` = draw tight), and credere / cred- (`credere` = believe, trust).

12. All study pages have a small suffix tip labeled `Suffix` in the top-left corner (`web/suffix-tip.js`). Hovering over the square opens a narrow single column of intuitive suffix cards in the current page; moving the mouse away closes it. Touch and keyboard users can toggle it by activating the square.

13. Flip cards (`cards.html`) and review (`review.html`) show a right-hand `更多例句` panel on desktop (>980px wide): each word's extra bilingual sentences (`en` then `zh`, target word highlighted) loaded by `web/sentences.js` from `../sentences/<file>.json` (`bookN.json` for 2000 Core, `eew4000-bookN.json` for 4000 Essential; shape `{series, book, sentences: {vocabId: [{en, zh}, ...]}}`). The panel hides sentence bodies until the answer face is shown (flip mode front / review front); missing files or an empty map degrade to a quiet placeholder. Sentence content is authored as part files under `sentences/parts/<bookStem>__<start>__<end>.json` and merged with `python scripts/merge_sentences.py`; `scripts/pack_mac.py` copies `web/sentences.js` and `sentences/*.json` into the Mac zip.

14. Study log (`web/study-log.js`, `web/stats.js`, `web/stats.html`): every study page tracks active time (page visible and interaction within 90 s, or audio playing), viewed words, page breakdown, and last position; idle gaps over 5 minutes start a new session. The current session is cached in `localStorage.core2000_study_session_v1` and upserted via `PUT /api/study` to `study/YYYY-MM-DD.json` (see `GET /api/study?date=YYYY-MM-DD` and `GET /api/study?limit=N`). `stats.html` shows today's duration/word count/session timeline and the last 7 days; `index.html` shows a compact today strip (`web/today-summary.js`). `scripts/pack_mac.py` copies the study log web files and `study/*.json`; `serve.py` exposes the `/api/study` endpoints.

## Clip

```bash
python3 scripts/clip_notebook.py notebook-book2-….json -o output/review.mp3
```

## Generated bilingual notebook audio

```bash
H:\Frank\venvs\2000words-tts\Scripts\python.exe scripts/build_notebook_tts.py
# 4000 Essential, one book at a time (e.g. Book 1), with 1000% + limiter copies:
H:\Frank\venvs\2000words-tts\Scripts\python.exe scripts/build_notebook_tts.py --series 4000 --book 1 --loud
# Only words with a star (1/2) or a non-empty memory hint:
H:\Frank\venvs\2000words-tts\Scripts\python.exe scripts/build_notebook_tts.py --series 4000 --book 2 --focus-only --loud
```

Uses local Qwen3-TTS on CUDA to generate both English words and Chinese meanings for all 2000 Core notebook entries, and for 4000 Essential notebooks via `--series 4000 --book N`. Each English word is followed by 500 ms of silence and its Chinese meaning; consecutive entries are separated by 1 second. Combined and per-book MP3s, subtitles, and cached clips are written to `output/notebook-tts/` (`2000-notebook-*.{mp3,srt,json}`, `4000-notebook-*.{mp3,srt,json}`). `--focus-only` keeps only words with a 1/2 star in `stars/` or a non-empty hint in `hints/` (4000 uses `stars/eew4000-bookN.json`, `hints/eew4000-bookN.json`). `--loud` adds `loud/<name>-loud.mp3` rendered at 1000% gain with `alimiter` peak limiting (matching the 2000 loud set). Existing app audio remains unchanged.

## Mac zip

One zip: Books 1–4 seekable + web + skill. No Track folders, no Whisper models.
