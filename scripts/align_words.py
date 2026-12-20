"""Align each vocab word to absolute timestamps using the merged transcript."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORDS = ROOT / "web" / "assets" / "words.json"
TRANSCRIPT = ROOT / "data" / "transcript_segments.json"
OUT = WORDS


def norm(s: str) -> str:
    return re.sub(r"[^a-z]+", "", s.lower())


def main() -> None:
    if not TRANSCRIPT.exists():
        raise SystemExit(f"missing {TRANSCRIPT}; run transcribe_all.py first")

    words_doc = json.loads(WORDS.read_text(encoding="utf-8"))
    cues = json.loads(TRANSCRIPT.read_text(encoding="utf-8"))

    # Build searchable cue list with normalized tokens
    cue_norms = []
    for c in cues:
        tokens = re.findall(r"[A-Za-z']+", c["text"])
        cue_norms.append([norm(t) for t in tokens])

    aligned = 0
    for w in words_doc["words"]:
        target = norm(w["word"])
        if not target:
            continue
        unit_start = w["audio"].get("unitStart") or 0
        unit_end = w["audio"].get("unitEnd") or 10**9
        def_start = w["audio"].get("definitionStart") or unit_start
        def_end = w["audio"].get("definitionEnd") or unit_end

        # Prefer definition-track window; fall back to whole unit
        best = None
        for window in ((def_start, def_end), (unit_start, unit_end)):
            for i, c in enumerate(cues):
                if c["end"] < window[0] or c["start"] > window[1]:
                    continue
                if target in cue_norms[i] or any(t.startswith(target) for t in cue_norms[i]):
                    # Expand to include following definition/example cues (up to ~25s or next word cue)
                    start = c["start"]
                    end = c["end"]
                    for j in range(i + 1, min(i + 6, len(cues))):
                        if cues[j]["start"] > window[1]:
                            break
                        if cues[j]["start"] - start > 28:
                            break
                        # stop if next cue begins another headword-like short token line? keep simple
                        end = max(end, cues[j]["end"])
                        # stop after we likely covered def+example (~2-3 sentences)
                        if end - start >= 12 and j >= i + 1:
                            # continue one more if still short
                            if end - start >= 18:
                                break
                    best = (start, end)
                    break
            if best:
                break

        if best:
            w["audio"]["start"] = round(best[0], 3)
            w["audio"]["end"] = round(best[1], 3)
            aligned += 1

    OUT.write_text(json.dumps(words_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Aligned {aligned}/{len(words_doc['words'])} words -> {OUT}")


if __name__ == "__main__":
    main()
