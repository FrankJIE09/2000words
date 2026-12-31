"""Build vocab.json / words.json for 4000 Essential books from official lists + ASR.

Usage:
  python scripts/extract_vocab_eew4000.py
  python scripts/extract_vocab_eew4000.py 1
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from book_paths import ROOT, assets_dir

WORDLIST_DIR = ROOT / "4000-essential" / "wordlists" / "parsed"
UNIT_TITLES_PATH = ROOT / "4000-essential" / "unit_titles.json"


def unit_title(book: int, unit: int) -> str:
    try:
        data = json.loads(UNIT_TITLES_PATH.read_text(encoding="utf-8"))
    except Exception:
        return f"Unit {unit}"
    title = ((data.get("books") or {}).get(str(book)) or {}).get(str(unit))
    return str(title).strip() or f"Unit {unit}"


def fold(text: str) -> str:
    raw = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in raw if not unicodedata.combining(ch))


def compact(text: str) -> str:
    t = fold(text or "").lower().replace("'", "")
    return re.sub(r"[^a-z]", "", t)


ASR_VARIANTS = {
    "gulf": ["golf"],
    "bare": ["bear"],
    "tale": ["tail"],
    "ought": ["aught"],
    "accompany": ["company"],
    "sole": ["soul"],
    "offense": ["offence"],
    "van": ["ban"],
    "fierce": ["fears"],
    "archeological": ["archaeological"],
    "archeology": ["archaeology"],
    "cite": ["site"],
    "complement": ["compliment"],
    "err": ["air"],
    "erroneous": ["aronias"],
    "homogeneous": ["homogenous"],
    "arc": ["ark"],
    "stake": ["steak"],
    "pastime": ["pass time", "passtime"],
    "ferry": ["fairy"],
    "altogether": ["all together"],
    "vehement": ["vihemant", "vehemant"],
    "aisle": ["isle"],
    "idle": ["idol"],
    "pea": ["peas"],
    "adjoin": ["a join", "ajoin"],
    "feat": ["feet"],
    "corps": ["core"],
    "reign": ["rain"],
    "orangutan": ["orangatang", "arangatang"],
    "guerilla": ["gorilla"],
    "hearty": ["hardy"],
    "etc": ["etc"],
}


def edit_distance(a: str, b: str) -> int:
    na, nb = compact(a), compact(b)
    prev = list(range(len(nb) + 1))
    for i, ca in enumerate(na, 1):
        cur = [i]
        for j, cb in enumerate(nb, 1):
            cur.append(min(cur[j - 1] + 1, prev[j] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def inflected(a: str, b: str) -> bool:
    na, nb = compact(a), compact(b)
    if not na or not nb:
        return False
    short, long_ = (na, nb) if len(na) <= len(nb) else (nb, na)
    if not long_.startswith(short):
        return False
    return long_[len(short) :] in {"s", "es", "ed", "ing", "d", "er", "est"}


def similar(a: str, b: str) -> bool:
    na, nb = compact(a), compact(b)
    if not na or not nb:
        return False
    if na == nb or inflected(na, nb):
        return True
    if na[0] != nb[0]:
        return False
    # Short words collide easily (case/cease, tale/tail); rely on variants/exact forms.
    if max(len(na), len(nb)) <= 5:
        return False
    if abs(len(na) - len(nb)) > 2:
        return False
    limit = 1 if max(len(na), len(nb)) <= 7 else 2
    return edit_distance(na, nb) <= limit


def word_forms(word: str) -> list[str]:
    forms = [word]
    forms.extend(ASR_VARIANTS.get((word or "").lower(), []))
    out = []
    seen = set()
    for form in forms:
        key = form.lower()
        if key not in seen:
            seen.add(key)
            out.append(form)
    return out


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def group_tracks(cues: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for cue in cues:
        grouped.setdefault(cue.get("track") or "", []).append(cue)
    return grouped


def cue_tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z][A-Za-z'\-]*", fold(text or ""))


def phrase_at(tokens: list[str], index: int, word: str) -> int:
    parts = [p for p in re.split(r"\s+", word or "") if p]
    if not parts or index + len(parts) > len(tokens):
        return 0
    if all(similar(tokens[index + k], parts[k]) for k in range(len(parts))):
        return len(parts)
    return 0


INTRO_TOKENS = {"unit", "word", "list", "words", "essential", "english"}


def cue_head_match(text: str, word: str) -> tuple[int, list[str]] | None:
    tokens = cue_tokens(text)
    if not tokens:
        return None
    intro = any(tok.lower() in INTRO_TOKENS for tok in tokens[:4])
    lead = tokens[0].lower() in {"a", "an", "the", "to", "if", "when", "something"}
    max_i = 7 if intro or lead else 2
    forms = word_forms(word)
    for i in range(0, min(len(tokens), max_i + 1)):
        for form in forms:
            n = phrase_at(tokens, i, form)
            if n:
                return i, tokens[i : i + n]
        if i + 1 < len(tokens):
            joined = compact(tokens[i] + tokens[i + 1])
            target = compact(word)
            if target and joined == target:
                return i, tokens[i : i + 2]
    return None


def definition_match(text: str, definition: str) -> bool:
    snippet = compact(definition)
    if len(snippet) < 16:
        return False
    blob = compact(text)
    return snippet[:18] in blob or snippet[:24] in blob


def find_word_hits(
    cues: list[dict], words: list[str], definitions: list[str] | None = None
) -> list[tuple[int, int] | None]:
    """Return (cue_index, token_index) for each official headword, in order."""
    hits: list[tuple[int, int] | None] = []
    cursor = 0
    definitions = definitions or [""] * len(words)
    for word, definition in zip(words, definitions):
        found = None
        for ci in range(cursor, len(cues)):
            matched = cue_head_match(cues[ci].get("text") or "", word)
            if matched:
                found = (ci, matched[0])
                break
        if not found and definition:
            for ci in range(cursor, len(cues)):
                if definition_match(cues[ci].get("text") or "", definition):
                    found = (ci, 0)
                    break
        hits.append(found)
        if found:
            cursor = found[0] + 1
    return hits


def unused_head_cues(
    cues: list[dict], hits: list[tuple[int, int] | None], index: int
) -> list[int]:
    prev = next((hits[j][0] for j in range(index - 1, -1, -1) if hits[j]), -1)
    nxt = next((hits[j][0] for j in range(index + 1, len(hits)) if hits[j]), len(cues))
    used = {hit[0] for hit in hits if hit}
    leftover = []
    for ci in range(prev + 1, nxt):
        if ci in used:
            continue
        tokens = cue_tokens(cues[ci].get("text") or "")
        if len(tokens) == 1 and tokens[0].lower() not in INTRO_TOKENS:
            leftover.append(ci)
    return leftover


def passage_from_hits(
    cues: list[dict], hits: list[tuple[int, int] | None], index: int, track_end: float
) -> tuple[float, float, str, str]:
    hit = hits[index]
    nxt = next((hits[j] for j in range(index + 1, len(hits)) if hits[j]), None)
    if hit:
        start_i = hit[0]
        start = float(cues[start_i]["start"])
    else:
        prev = next((hits[j] for j in range(index - 1, -1, -1) if hits[j]), None)
        start_i = (prev[0] + 1) if prev else 0
        start = float(cues[start_i]["start"]) if cues and start_i < len(cues) else 0.0
    later = [h[0] for h in hits if h and h[0] > start_i]
    if later:
        end_i = min(later) - 1
        end = float(cues[end_i]["end"]) if cues and end_i >= 0 else start + 0.8
    elif nxt:
        end_i = max(start_i, nxt[0] - 1)
        end = float(cues[end_i]["end"]) if cues and end_i >= 0 else start + 0.8
    else:
        end_i = len(cues) - 1
        end = float(cues[end_i]["end"]) if cues else track_end
    end = max(end, start + 0.6)
    texts = []
    if cues:
        lo = min(max(start_i, 0), len(cues) - 1)
        hi = min(max(end_i, lo), len(cues) - 1)
        texts = [str(cues[i].get("text") or "").strip() for i in range(lo, hi + 1)]
    blob = " ".join(t for t in texts if t)
    return start, end, blob, ""


def split_example(blob: str, word: str, definition: str, aliases: list[str] | None = None) -> tuple[str, str]:
    text = re.sub(r"\s+", " ", blob or "").strip()
    desc = (definition or "").strip()
    if desc and desc[-1] not in ".!?":
        desc += "."
    if not text:
        return desc, ""
    labels = [word] + list(aliases or [])
    for label in labels:
        if not label:
            continue
        stripped = re.sub(rf"(?i)^{re.escape(label)}\b[\s.:]*", "", text).strip()
        if stripped != text:
            text = stripped
            break
    else:
        text = re.sub(rf"(?i)^{re.escape(word)}\b[\s.:]*", "", text).strip()
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\"'])", text)
    parts = [p.strip() for p in parts if p.strip()]
    example = ""
    if len(parts) >= 2:
        example = parts[-1]
        if not desc:
            desc = parts[0]
            if desc and desc[-1] not in ".!?":
                desc += "."
    elif parts:
        # One spoken sentence: keep official definition, use sentence as example if it isn't the definition.
        sent = parts[0]
        if compact(word) in compact(sent) and (not desc or compact(desc)[:18] not in compact(sent)):
            example = sent
        elif not desc:
            desc = sent
    return desc, example


def extract_book(book: int) -> dict:
    assets = assets_dir("4000", book)
    official = load_json(WORDLIST_DIR / f"book{book}.json")
    cues = load_json(assets / "transcript_segments.json")
    offsets = load_json(assets / "track_offsets.json")
    grouped = group_tracks(cues)
    by_unit: dict[int, list[dict]] = {}
    for row in official.get("words") or []:
        by_unit.setdefault(int(row["unit"]), []).append(row)

    entries = []
    for unit in range(1, 31):
        words = by_unit.get(unit) or []
        list_track = f"Track{unit:02d}-1.mp3"
        story_track = f"Track{unit:02d}-2.mp3"
        list_cues = grouped.get(list_track, [])
        meta = next((o for o in offsets if o["track"] == list_track), None)
        track_end = float(meta["end"]) if meta else 0.0
        hits = find_word_hits(
            list_cues,
            [w["word"] for w in words],
            [w.get("definition") or "" for w in words],
        )
        used = {hit[0] for hit in hits if hit}
        for i, item in enumerate(words):
            if hits[i]:
                continue
            for ci, cue in enumerate(list_cues):
                if ci in used:
                    continue
                if cue_head_match(cue.get("text") or "", item["word"]):
                    hits[i] = (ci, 0)
                    used.add(ci)
                    break
        used = {hit[0] for hit in hits if hit}
        for i, item in enumerate(words):
            if hits[i]:
                continue
            target = compact(item["word"])
            for ci, cue in enumerate(list_cues):
                tokens = cue_tokens(cue.get("text") or "")
                if any(compact(tok) == target for tok in tokens):
                    hits[i] = (ci, 0)
                    used.add(ci)
                    break
        spoken_override: dict[int, str] = {}
        unmatched = [i for i, hit in enumerate(hits) if not hit]
        used = {hit[0] for hit in hits if hit}
        extra_heads = []
        official_forms = [w["word"] for w in words]
        for ci, cue in enumerate(list_cues):
            if ci in used:
                continue
            tokens = cue_tokens(cue.get("text") or "")
            if len(tokens) != 1 or tokens[0].lower() in INTRO_TOKENS:
                continue
            spoken = tokens[0].lower()
            if any(similar(spoken, form) or cue_head_match(spoken, form) for form in official_forms):
                continue
            extra_heads.append((ci, spoken))
        if len(unmatched) == 1 and len(extra_heads) == 1:
            i = unmatched[0]
            ci, spoken = extra_heads[0]
            hits[i] = (ci, 0)
            spoken_override[i] = spoken
        else:
            for i in unmatched:
                leftover = unused_head_cues(list_cues, hits, i)
                leftover = [
                    ci
                    for ci in leftover
                    if not any(
                        cue_head_match(list_cues[ci].get("text") or "", other["word"])
                        for other in words
                    )
                ]
                if len(leftover) == 1:
                    hits[i] = (leftover[0], 0)
                    spoken = " ".join(cue_tokens(list_cues[leftover[0]].get("text") or "")).lower()
                    if spoken:
                        spoken_override[i] = spoken
        for i, item in enumerate(words):
            start, end, blob, _ = passage_from_hits(list_cues, hits, i, track_end)
            aliases: list[str] = []
            if hits[i]:
                matched = cue_head_match(list_cues[hits[i][0]].get("text") or "", item["word"])
                if matched:
                    alias = " ".join(matched[1]).strip().lower()
                    cleaned = re.sub(r"^(a|an|the)\s+", "", alias).strip()
                    if cleaned and compact(cleaned) != compact(item["word"]):
                        aliases.append(cleaned)
            display_word = item["word"]
            if i in spoken_override:
                spoken = spoken_override[i]
                if compact(spoken) != compact(item["word"]):
                    # Current audio may teach a replacement headword.
                    aliases.append(item["word"])
                    display_word = spoken
            desc, example = split_example(
                blob, display_word, item.get("definition") or "", aliases
            )
            if display_word != item["word"]:
                asr_desc, asr_ex = split_example(blob, display_word, "", aliases)
                desc = asr_desc or desc
                example = asr_ex or example
            key = compact(display_word) or "word"
            part = int(item.get("part") or (1 if i < 10 else 2))
            entries.append(
                {
                    "id": f"e4b{book}_u{unit}p{part}_{key}",
                    "series": "4000",
                    "book": book,
                    "unit": unit,
                    "part": part,
                    "theme": unit_title(book, unit),
                    "word": display_word,
                    "officialWord": item["word"],
                    "aliases": aliases,
                    "pos": item.get("pos") or "",
                    "description": desc,
                    "example": example,
                    "audio": {
                        "start": round(start, 3),
                        "end": round(end, 3),
                        "listStart": round(start, 3),
                        "listEnd": round(end, 3),
                    },
                    "track": list_track,
                    "listTrack": list_track,
                    "storyTrack": story_track,
                }
            )

    uniq = []
    seen = set()
    for entry in entries:
        eid = entry["id"]
        n = 2
        while eid in seen:
            eid = f"{entry['id']}_{n}"
            n += 1
        entry["id"] = eid
        seen.add(eid)
        uniq.append(entry)
    return {
        "series": "4000",
        "book": book,
        "count": len(uniq),
        "withDescription": sum(1 for e in uniq if e["description"]),
        "withExample": sum(1 for e in uniq if e["example"]),
        "words": uniq,
    }


def write_words_json(book: int, vocab: dict) -> None:
    assets = assets_dir("4000", book)
    words = []
    for i, item in enumerate(vocab.get("words") or [], 1):
        words.append(
            {
                "id": f"w{i:04d}",
                "unit": item["unit"],
                "theme": item.get("theme") or unit_title(book, int(item["unit"])),
                "word": item["word"],
                "aliases": item.get("aliases") or [],
                "pos": item.get("pos") or "",
                "definition": item.get("description") or "",
                "example": item.get("example") or "",
                "audio": {
                    "start": item["audio"]["start"],
                    "end": item["audio"]["end"],
                },
                "tracks": [item.get("listTrack"), item.get("storyTrack")],
            }
        )
    payload = {
        "series": "4000",
        "book": f"4000 Essential English Words {book}",
        "wordCount": len(words),
        "words": words,
    }
    (assets / "words.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def merge_previous(book: int, data: dict) -> None:
    out = assets_dir("4000", book) / "vocab.json"
    if not out.exists():
        return
    try:
        prev = json.loads(out.read_text(encoding="utf-8"))
    except Exception:
        return
    by_id = {w.get("id"): w for w in prev.get("words") or [] if w.get("id")}
    for item in data.get("words") or []:
        old = by_id.get(item.get("id"))
        if not old:
            continue
        for field in ("zh", "zhAudio", "phonetic", "phoneticUS", "phoneticUK"):
            if old.get(field):
                item[field] = old[field]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("book", nargs="?", type=int, choices=[1, 2, 3, 4, 5, 6])
    args = ap.parse_args()
    books = [args.book] if args.book else [1, 2, 3, 4, 5, 6]
    for n in books:
        data = extract_book(n)
        merge_previous(n, data)
        out = assets_dir("4000", n) / "vocab.json"
        out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        write_words_json(n, data)
        odd = []
        for u in range(1, 31):
            nwords = sum(1 for w in data["words"] if w["unit"] == u)
            if nwords != 20:
                odd.append(f"U{u}={nwords}")
        print(
            f"4000 book{n}: {data['count']} words, desc={data['withDescription']} "
            f"example={data['withExample']} -> {out}",
            flush=True,
        )
        if odd:
            print("  odd counts:", ", ".join(odd), flush=True)


if __name__ == "__main__":
    main()
