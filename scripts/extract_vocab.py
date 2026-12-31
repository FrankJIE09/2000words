"""Extract unit vocabulary (word list + description) from transcript cues.

Each unit uses 5 tracks: list / definitions / list / definitions / reading.
ASR often repeats headwords, dumps a whole list into one cue, or merges
the headword into the definition sentence.

Usage:
  python scripts/extract_vocab.py
  python scripts/extract_vocab.py 2
"""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

UNIT_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
}
UNIT_LEAD_RE = re.compile(
    r"(?i)^\s*(?:unit\s+)?(?:\d{1,2}|one|two|three|four|five|six|seven|eight|"
    r"nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen)\b\s*[.:,]?\s*"
)
JUNK = {
    "music",
    "copyright",
    "reserved",
    "publishing",
    "english",
    "words",
    "book",
    "core",
}
ALIASES = {
    "harbour": "harbor",
    "traveller": "traveler",
    "honour": "honor",
    "ake": "ache",
    "acuse": "accuse",
    "hud": "hut",
    "a sleep": "asleep",
    "all together": "altogether",
    "bath tub": "bathtub",
    "car sick": "carsick",
    "carcic": "carsick",
    "waste": "waist",
    "mary": "merry",
    "sent": "cent",
    "scent": "cent",
}
# ASR spellings that should still match the same headword.
MATCH_ALIAS = {
    "mary": "merry",
    "heal": "heel",
    "carcic": "carsick",
    "sent": "cent",
    "scent": "cent",
    "harbour": "harbor",
    "traveller": "traveler",
    "honour": "honor",
}
SLIPS = {
    "year": "gear",
    "sion": "tension",
    "waste": "waist",
    "ake": "ache",
    "hud": "hut",
    "acuse": "accuse",
    "prey": "pray",
    "carcic": "carsick",
    "death": "deaf",
    "wait": "weight",
    "break": "brake",
    "mary": "merry",
    "peace": "piece",
    "flower": "flour",
    "scent": "cent",
    "addition": "edition",
    "wonder": "wander",
    "mary": "merry",
}
INFLECT = {"s", "es", "ed", "ing", "ly", "d"}
DEF_START_RE = re.compile(
    r"(?i)^(a|an|the|to|when|if|someone|something)\b|^(?:[A-Za-z]+ )?(?:is|are|means)\b"
)


def fold(text: str) -> str:
    raw = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in raw if not unicodedata.combining(ch))


def edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(cur[j - 1] + 1, prev[j] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def norm_word(text: str) -> str:
    t = fold(text or "").lower().replace("’", "'").replace("-", " ")
    t = re.sub(r"[^a-z\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return ALIASES.get(t, t)


def compact(text: str) -> str:
    return norm_word(text).replace(" ", "")


def match_key(text: str) -> str:
    key = compact(text)
    return MATCH_ALIAS.get(key, key)


def similar(a: str, b: str) -> bool:
    na, nb = compact(a), compact(b)
    if not na or not nb:
        return False
    if na == nb or match_key(a) == match_key(b):
        return True
    shorter, longer = (na, nb) if len(na) <= len(nb) else (nb, na)
    if longer.startswith(shorter) and longer[len(shorter) :] in INFLECT and len(shorter) >= 4:
        return True
    dist = edit_distance(na, nb)
    n = max(len(na), len(nb))
    if n <= 6:
        return dist == 0
    if n <= 8:
        return dist <= 1
    return dist <= 2


def unit_number(text: str) -> int | None:
    raw = fold(text or "").strip()
    m = re.search(
        r"(?i)\bunit\s+(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|"
        r"ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen)\b",
        raw,
    )
    if not m:
        m = re.match(r"(?i)^\s*(\d{1,2})\s*[.:,]\s*[A-Za-z]", raw)
    if not m:
        return None
    token = m.group(1).lower()
    if token.isdigit():
        n = int(token)
        return n if 1 <= n <= 16 else None
    return UNIT_WORDS.get(token)


def clean_theme(text: str) -> str:
    raw = re.sub(r"\s+", " ", fold(text or "").strip())
    raw = UNIT_LEAD_RE.sub("", raw)
    raw = re.sub(r"(?i)^unit\s+", "", raw).strip(" .,:-")
    if not raw:
        return ""
    first = raw.split(",")[0].strip(" .,:-")
    if "," in raw and len([p for p in raw.split(",") if p.strip()]) >= 3:
        return first.split(".")[0].strip()
    if len(first.split()) > 6 or len(first) > 40:
        return ""
    return first.split(".")[0].strip()


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def group_tracks(cues: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for cue in cues:
        grouped.setdefault(cue.get("track") or "", []).append(cue)
    return grouped


def unit_base_index(offsets: list[dict]) -> int:
    for i, row in enumerate(offsets):
        if row.get("track") == "Track02.mp3":
            return i
    return 0


def split_repeat_label(piece: str) -> str:
    raw = re.sub(r"\s+", " ", (piece or "").strip(" .;:"))
    bits = [b.strip(" .;:") for b in re.split(r"[.]+", raw) if b.strip(" .;:")]
    if len(bits) >= 2 and len({compact(b) for b in bits}) == 1:
        return bits[0]
    words = raw.split()
    if len(words) == 2 and compact(words[0]) == compact(words[1]):
        return words[0].strip(" .;:")
    return raw


def split_list_pieces(text: str) -> list[str]:
    raw = fold(text or "").strip()
    if not raw:
        return []
    raw = UNIT_LEAD_RE.sub("", raw)
    raw = re.sub(r"(?i)^\s*unit\s+", "", raw)
    if "," in raw:
        parts = [p.strip(" .;:") for p in raw.split(",")]
    else:
        cleaned = raw.strip(" .;:")
        words = cleaned.split()
        if 1 <= len(words) <= 4 and len(cleaned) <= 40:
            parts = [cleaned]
        else:
            parts = [p.strip(" .;:") for p in re.split(r"[.;]", cleaned) if p.strip(" .;:")]
    return [split_repeat_label(p) for p in parts if split_repeat_label(p)]


def collect_theme(cues: list[dict], unit: int) -> str:
    texts = [fold(c.get("text") or "").strip() for c in cues]
    for i, text in enumerate(texts):
        if unit_number(text) != unit:
            continue
        theme = clean_theme(text)
        if theme and compact(theme) not in JUNK and len(theme.split()) <= 5:
            return theme
        if i + 1 < len(texts):
            nxt = texts[i + 1]
            if nxt and len(nxt.split()) <= 5 and "," not in nxt and not unit_number(nxt):
                return nxt.strip(" .,:-")
    for text in texts[:3]:
        theme = clean_theme(text)
        if theme and len(theme.split()) <= 5 and "," not in text:
            return theme
    return ""


def parse_word_list(cues: list[dict], theme: str = "") -> list[dict]:
    theme_key = compact(theme)
    words: list[dict] = []
    seen: set[str] = set()
    for cue in cues:
        text = fold(cue.get("text") or "").strip()
        if not text:
            continue
        if unit_number(text) and "," not in text and text.count(".") <= 1 and len(text.split()) <= 6:
            continue
        for piece in split_list_pieces(text):
            key = compact(piece)
            if not key or key in JUNK:
                continue
            # A theme title at the start of the list is not a vocabulary item.
            if theme_key and key == theme_key and not words:
                continue
            if unit_number(piece) and len(piece.split()) <= 3:
                continue
            if len(re.sub(r"[^A-Za-z]", "", piece)) < 2:
                continue
            if words and compact(words[-1]["word"]) == key:
                words[-1]["listEnd"] = float(cue["end"])
                continue
            if key in seen:
                continue
            seen.add(key)
            display = ALIASES.get(norm_word(piece), split_repeat_label(piece))
            words.append(
                {
                    "word": display.lower(),
                    "listStart": float(cue["start"]),
                    "listEnd": float(cue["end"]),
                    "listTrack": cue.get("track"),
                }
            )
    return words


def cue_is_short_label(text: str) -> bool:
    raw = fold(text or "").strip(" .;:")
    words = raw.split()
    if not (1 <= len(words) <= 3 and len(raw) <= 28):
        return False
    if re.search(r"[.!?]", raw):
        return False
    if len(words) == 1 and re.match(
        r"(?i)^(this|that|these|those|my|our|his|her|their|some|a|an|the|there|"
        r"she|he|they|we|i|you|it|if|or|and)$",
        raw,
    ):
        return False
    if len(words) >= 2 and re.match(
        r"(?i)^(this|that|these|those|my|our|his|her|their|some|the|there|"
        r"she|he|they|we|please|everyone|with|of|and|or|to|in|on|for|from)\b",
        raw,
    ):
        return False
    if DEF_START_RE.search(raw) and len(words) > 1 and norm_word(raw) not in ALIASES and compact(raw) not in {"asleep"}:
        return False
    if len(words) == 3 and re.search(r"(?i)\b(is|are|was|were|to|and|or|for|with)\b", raw):
        return False
    return True


def parse_def_heads(cues: list[dict], theme: str, unit: int) -> list[dict]:
    heads = []
    theme_key = compact(theme)
    for cue in cues:
        text = fold(cue.get("text") or "").strip()
        if not text:
            continue
        if unit_number(text) == unit and "," not in text and len(text.split()) <= 8:
            continue
        if theme_key and compact(clean_theme(text) or text) == theme_key and cue_is_short_label(text):
            continue
        label = None
        trailing = None
        m_trail = re.search(r"[.!?]\s+([A-Z][A-Za-z'\-]*(?:\s+[A-Za-z][A-Za-z'\-]*){0,2})\s*$", text)
        if m_trail and cue_is_short_label(m_trail.group(1)):
            trailing = m_trail.group(1)
        if cue_is_short_label(text) and len(text.split()) <= 2:
            # Continuation fragments like "moving pictures." are not headwords.
            nxt = ""
            idx = cues.index(cue)
            if idx + 1 < len(cues):
                nxt = fold(cues[idx + 1].get("text") or "")
            label_key = compact(text)
            nxt_key = compact(nxt)
            nxt_tokens = re.findall(r"[A-Za-z']+", nxt)
            if nxt and (
                (label_key and label_key in nxt_key)
                or similar((nxt.split()[0] if nxt.split() else ""), text)
                or any(similar(tok, text) for tok in nxt_tokens)
            ):
                label = split_repeat_label(text)
        else:
            # "Film A film is..." / "Helmet A helmet is..."
            m = re.match(
                r"^([A-Za-z][A-Za-z'\-]*)\s+\1\b",
                text,
                re.I,
            )
            if not m:
                m = re.match(
                    r"^([A-Za-z][A-Za-z'\-]*)\s+(?:a|an|the|to)\s+\1\b",
                    text,
                    re.I,
                )
            if m:
                label = m.group(1)
        for cand in (label, trailing):
            if not cand:
                continue
            key = compact(cand)
            if not key or key in JUNK or (theme_key and key == theme_key):
                continue
            if heads and similar(heads[-1]["word"], cand):
                continue
            heads.append(
                {
                    "word": ALIASES.get(norm_word(cand), cand).lower(),
                    "listStart": float(cue["start"]),
                    "listEnd": float(cue["end"]),
                    "listTrack": cue.get("track"),
                }
            )
    return heads


def slip_fix(word: str, hint: str = "") -> str:
    raw = re.sub(r"[^a-z\s]", " ", fold(word or "").lower())
    raw = re.sub(r"\s+", " ", raw).strip()
    if raw in SLIPS:
        return SLIPS[raw]
    if raw in ALIASES:
        return ALIASES[raw]
    key = compact(word)
    if key in SLIPS:
        return SLIPS[key]
    hint_raw = re.sub(r"\s+", " ", re.sub(r"[^a-z\s]", " ", fold(hint or "").lower())).strip()
    if hint_raw in SLIPS:
        return SLIPS[hint_raw]
    return word


def choose_words(list_words: list[dict], def_heads: list[dict], def_cues: list[dict] | None = None) -> list[dict]:
    labels = []
    seen = set()
    for head in def_heads:
        key = compact(head["word"])
        if not key or key in seen or not (cue_is_short_label(head["word"]) or len(head["word"].split()) <= 2):
            continue
        seen.add(key)
        labels.append(head)
    def_blob = compact(" ".join(fold(c.get("text") or "") for c in (def_cues or [])))

    source = list_words[:10]
    list_ok = len(list_words) == 10 and all(
        cue_is_short_label(w["word"]) or len(w["word"].split()) <= 2 for w in list_words[:10]
    )
    if len(labels) == 10 and not list_ok:
        rebuilt = []
        for lab in labels[:10]:
            match = next((w for w in list_words if similar(w["word"], lab["word"])), None)
            src = match or lab
            word = lab["word"]
            if match and similar(match["word"], lab["word"]) and compact(match["word"]) not in SLIPS:
                word = match["word"]
            elif (
                match
                and compact(lab["word"]).endswith(compact(match["word"]))
                and len(compact(lab["word"])) >= len(compact(match["word"])) + 3
                and not any(compact(w["word"]) == compact(lab["word"]) for w in list_words)
            ):
                word = lab["word"]
            rebuilt.append(
                {
                    "word": word.lower(),
                    "listStart": float(src["listStart"]),
                    "listEnd": float(src["listEnd"]),
                    "listTrack": src.get("listTrack") or lab.get("listTrack"),
                    "defHint": lab["word"],
                }
            )
        source = rebuilt
    elif len(list_words) < 10 and labels:
        rebuilt = list(list_words)
        have = {compact(w["word"]) for w in rebuilt}
        for i, lab in enumerate(labels):
            key = compact(lab["word"])
            if not key or key in have or any(similar(lab["word"], w["word"]) for w in rebuilt):
                continue
            insert_at = len(rebuilt)
            for later in labels[i + 1 :]:
                idx = next((j for j, w in enumerate(rebuilt) if similar(w["word"], later["word"])), None)
                if idx is not None:
                    insert_at = idx
                    break
            rebuilt.insert(insert_at, lab)
            have.add(key)
            if len(rebuilt) >= 10:
                break
        source = rebuilt[:10]
    elif len(list_words) > 10:
        source = list_words[:10]

    out = []
    for i, item in enumerate(source[:10]):
        hint = item.get("defHint") or item["word"]
        for lab in labels:
            if similar(lab["word"], item["word"]):
                hint = lab["word"]
                break
        word = slip_fix(item["word"], hint)
        raw = re.sub(r"\s+", " ", re.sub(r"[^a-z\s]", " ", fold(word).lower())).strip()
        if raw in SLIPS and (not def_blob or compact(SLIPS[raw]) in def_blob or compact(word) not in def_blob):
            word = SLIPS[raw]
        elif def_blob and compact(word) not in def_blob and hint and compact(hint) in def_blob:
            word = hint
        taken = {compact(w["word"]) for w in source}
        for lab in labels:
            lab_key = compact(lab["word"])
            word_key = compact(word)
            if (
                lab_key.endswith(word_key)
                and len(lab_key) >= len(word_key) + 3
                and lab_key in def_blob
                and lab_key not in taken
            ):
                word = lab["word"]
                hint = lab["word"]
                break
        out.append({**item, "word": word.lower(), "defHint": hint})
    # year/gear and similar slips can collapse two list items into one spelling.
    deduped = []
    seen = set()
    for item in out:
        key = compact(item["word"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    if len(deduped) < 10:
        for lab in labels:
            key = compact(lab["word"])
            if key and key not in seen:
                deduped.append({**lab, "word": slip_fix(lab["word"]).lower(), "defHint": lab["word"]})
                seen.add(key)
            if len(deduped) >= 10:
                break
    return deduped[:10]


def split_def_example(chunk: str) -> tuple[str, str]:
    text = re.sub(r"\s+", " ", (chunk or "").strip(" .;:-"))
    if not text:
        return "", ""
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\"])", text)
    if len(parts) == 1:
        parts = re.split(
            r"\s+(?=(?:He|She|They|We|I|My|The|This|It|You|There|Most|Many|he|she|they|we)\b)",
            text,
            maxsplit=1,
        )
    parts = [p.strip() for p in parts if p.strip()]
    desc = parts[0]
    if desc and desc[-1] not in ".!?":
        desc += "."
    example = " ".join(parts[1:]).strip()
    return desc, example


def match_headword(text: str, word: str) -> tuple[str, str] | None:
    raw = fold(text or "").strip()
    if not raw or not word:
        return None
    label = split_repeat_label(raw)
    if cue_is_short_label(raw):
        # Whole-cue match only: "Stomach ache" must not count as "stomach".
        if similar(label, word) or similar(raw, word):
            return "label", ""
        return None
    # "fishing is the sport..." / "Lemon A lemon is..." / "Stomach ache A stomach ache is..."
    n = max(1, len(norm_word(word).split()))
    tokens = raw.split()
    head = " ".join(tokens[:n])
    # Also allow the spoken form "stomach ache" for stomachache.
    if not similar(head, word) and len(tokens) >= 2:
        head2 = " ".join(tokens[:2])
        if similar(head2, word):
            head = head2
            n = 2
    if similar(head, word) or similar(tokens[0].strip(".:"), word):
        rest = raw[len(head) :].strip(" .:") if similar(head, word) else raw[len(tokens[0]) :].strip(" .:")
        if not rest:
            return "label", ""
        if DEF_START_RE.search(rest) or similar(rest.split()[0], word):
            return "merged", rest
        return None
    m = re.match(rf"(?i)^{re.escape(fold(word))}\b[\s.:]+(.+)$", raw)
    if m:
        rest = m.group(1).strip()
        if rest and (DEF_START_RE.search(rest) or similar(rest.split()[0], word)):
            return "merged", rest
    return None


def trailing_next_headword(text: str, word: str) -> str | None:
    raw = fold(text or "").strip()
    m = re.search(
        rf"(?i)(.+?[.!?])\s+({re.escape(fold(word))}|[A-Za-z][A-Za-z'\-]*)\s*[.!]?\s*$",
        raw,
    )
    if not m:
        return None
    if similar(m.group(2), word):
        return m.group(1).strip()
    return None


def parse_definitions_by_cue(cues: list[dict], words: list[dict], theme: str, unit: int) -> list[dict]:
    entries = [
        {
            **item,
            "parts": [],
            "defStart": None,
            "defEnd": None,
            "defTrack": None,
        }
        for item in words
    ]
    i = -1
    theme_key = compact(theme)

    def start_word(idx: int, cue: dict, rest: str = "") -> None:
        nonlocal i
        i = idx
        entries[i]["defStart"] = float(cue["start"])
        entries[i]["defEnd"] = float(cue["end"])
        entries[i]["defTrack"] = cue.get("track")
        entries[i]["parts"] = [rest] if rest else []

    for cue in cues:
        text = fold(cue.get("text") or "").strip()
        if not text:
            continue
        if i < 0 and unit_number(text) == unit and len(text.split()) <= 8:
            continue
        if i < 0 and theme_key and compact(text) == theme_key:
            continue

        # Trailing next headword on the previous example: "... ground. Cave"
        if 0 <= i < len(words) - 1:
            kept = trailing_next_headword(text, words[i + 1]["word"]) or trailing_next_headword(
                text, words[i + 1].get("defHint") or ""
            )
            if kept:
                entries[i]["parts"].append(kept)
                entries[i]["defEnd"] = float(cue["end"])
                start_word(i + 1, cue, "")
                continue

        hit_idx = None
        hit = None
        # Check the next expected word first so "Stomach ache" is not eaten by "stomach".
        order = []
        if i < 0:
            order = [0]
        else:
            if i + 1 < len(words):
                order.append(i + 1)
            order.append(i)
        for j in order:
            for cand in (words[j]["word"], words[j].get("defHint") or ""):
                got = match_headword(text, cand)
                if got:
                    hit_idx, hit = j, got
                    break
            if hit:
                break
        if hit_idx is not None and hit is not None:
            # Don't steal the current example just because it contains the next word
            # as a short label; short labels are safe, merged example sentences are not.
            if i >= 0 and hit_idx == i + 1 and hit[0] == "merged" and not cue_is_short_label(text):
                first = text.split()[0]
                if not similar(first.strip(".:"), words[hit_idx]["word"]) and not similar(
                    first.strip(".:"), words[hit_idx].get("defHint") or ""
                ):
                    hit_idx = None
            if hit_idx is not None:
                # The headword is spoken first ("Dentist"), then the sentences
                # ("A dentist is..."). Keep the headword cue as the clip start.
                # Example lines can also repeat the headword; keep collecting.
                if (
                    i >= 0
                    and hit_idx == i
                    and entries[i]["defStart"] is not None
                    and not cue_is_short_label(text)
                ):
                    piece = hit[1] if hit[0] == "merged" and hit[1] else text
                    entries[i]["parts"].append(piece)
                    entries[i]["defEnd"] = float(cue["end"])
                    continue
                start_word(hit_idx, cue, hit[1] if hit[0] == "merged" else "")
                continue

        if i < 0:
            if DEF_START_RE.search(text) or (words and similar(text.split()[0], words[0]["word"])):
                start_word(0, cue, text)
            continue

        # Missing headword: definition sentence for the next item.
        if i + 1 < len(words) and DEF_START_RE.search(text):
            nxt = words[i + 1]
            blob = compact(text)
            nxt_keys = {compact(nxt["word"]), compact(nxt.get("defHint") or "")}
            cur_keys = {compact(words[i]["word"]), compact(words[i].get("defHint") or "")}
            mentions_next = any(k and k in blob for k in nxt_keys)
            mentions_cur = any(k and k in blob for k in cur_keys)
            if mentions_next and not mentions_cur:
                start_word(i + 1, cue, text)
                continue
            if entries[i]["parts"] and len(entries[i]["parts"]) >= 2 and not mentions_cur:
                start_word(i + 1, cue, text)
                continue

        entries[i]["parts"].append(text)
        entries[i]["defEnd"] = float(cue["end"])

    filled = []
    for item in entries:
        parts = [p for p in item["parts"] if p]
        if len(parts) >= 2:
            desc = parts[0]
            example = " ".join(parts[1:]).strip()
            if desc and desc[-1] not in ".!?":
                desc += "."
        else:
            desc, example = split_def_example(" ".join(parts))
        start = float(item["defStart"] or item["listStart"])
        end = float(item["defEnd"] or item["listEnd"])
        filled.append(
            {
                **item,
                "description": desc,
                "example": example,
                "defStart": round(start, 3),
                "defEnd": round(max(end, start + 0.4), 3),
                "defTrack": item.get("defTrack") or item.get("listTrack"),
            }
        )
    return filled


class CueStream:
    def __init__(self, cues: list[dict]):
        self.cues = cues
        self.text = ""
        self.spans: list[tuple[int, int, int]] = []
        for i, cue in enumerate(cues):
            chunk = re.sub(r"\s+", " ", fold(cue.get("text") or "").strip())
            if not chunk:
                continue
            if self.text:
                self.text += " "
            a = len(self.text)
            self.text += chunk
            self.spans.append((a, len(self.text), i))

    def cue_at(self, pos: int) -> dict:
        if not self.spans:
            return {}
        pos = max(0, min(pos, max(0, len(self.text) - 1)))
        for a, b, i in self.spans:
            if a <= pos <= b:
                return self.cues[i]
        return self.cues[self.spans[-1][2]]

    def time_at(self, pos: int) -> float:
        if not self.spans:
            return 0.0
        pos = max(0, min(pos, len(self.text)))
        for a, b, i in self.spans:
            if a <= pos <= b:
                cue = self.cues[i]
                ratio = 0 if b == a else (pos - a) / (b - a)
                return float(cue["start"]) + ratio * (float(cue["end"]) - float(cue["start"]))
        return float(self.cues[self.spans[-1][2]]["end"])


def find_blob_headword(text: str, word: str, start: int) -> tuple[int, int] | None:
    variants = {norm_word(word), fold(word).lower(), compact(word)}
    for src, dst in ALIASES.items():
        if dst == norm_word(word) or src == norm_word(word):
            variants.update({src, dst})
    best = None
    for v in variants:
        if len(re.sub(r"[^a-z]", "", v)) < 2:
            continue
        escaped = re.escape(v).replace(r"\ ", r"[\s\-]+")
        pat = rf"(?i)(?<![A-Za-z]){escaped}(?![A-Za-z])"
        for m in re.finditer(pat, text):
            if m.start() < start:
                continue
            after = text[m.end() : m.end() + 40].lstrip(" .:")
            before = text[: m.start()].rstrip()
            at_boundary = (not before) or before[-1] in ".!?;:" or m.start() == start
            followed = bool(
                re.match(
                    rf"(?i)({re.escape(v)}\b|a|an|the|to|when|if|is|are|means|[A-Z])",
                    after,
                )
            )
            if at_boundary:
                return m.start(), m.end()
            if followed and (not before or before[-1] in ".!?;:,"):
                return m.start(), m.end()
            # Ignore mid-sentence mentions such as "a building" inside another definition.
    # fuzzy token
    for m in re.finditer(r"[A-Za-z][A-Za-z'\-]*", text[start:]):
        if similar(m.group(0), word):
            abs_start = start + m.start()
            before = text[:abs_start].rstrip()
            if (not before) or before[-1] in ".!?;:":
                return abs_start, start + m.end()
    return best


def parse_definitions_by_blob(cues: list[dict], words: list[dict]) -> list[dict]:
    stream = CueStream(cues)
    hits: list[tuple[int, int] | None] = []
    cursor = 0
    for item in words:
        hit = find_blob_headword(stream.text, item["word"], cursor) or find_blob_headword(
            stream.text, item.get("defHint") or item["word"], cursor
        )
        hits.append(hit)
        if hit:
            cursor = hit[1]
    filled = []
    for i, item in enumerate(words):
        hit = hits[i]
        next_hit = next((hits[j] for j in range(i + 1, len(hits)) if hits[j]), None)
        if hit:
            chunk_start, def_start_pos = hit[1], hit[0]
        else:
            prev_end = 0
            for j in range(i - 1, -1, -1):
                if hits[j]:
                    prev_end = hits[j][1]
                    break
            chunk_start = def_start_pos = prev_end
        chunk_end = next_hit[0] if next_hit else len(stream.text)
        desc, example = split_def_example(stream.text[chunk_start:chunk_end])
        start = stream.time_at(def_start_pos)
        end = stream.time_at(max(chunk_start, chunk_end - 1 if chunk_end else 0))
        cue = stream.cue_at(def_start_pos)
        filled.append(
            {
                **item,
                "description": desc,
                "example": example,
                "defStart": round(start, 3),
                "defEnd": round(max(end, start + 0.4), 3),
                "defTrack": cue.get("track") or item.get("listTrack"),
            }
        )
    return filled


def definition_quality(rows: list[dict]) -> int:
    score = 0
    for row in rows:
        desc = row.get("description") or ""
        if len(desc) >= 18:
            score += 2
        elif desc:
            score += 0
        word = compact(row.get("word") or "")
        if word and word in compact(desc):
            score += 1
    return score


def aligned_count(rows: list[dict]) -> int:
    n = 0
    for row in rows:
        word = compact(row.get("word") or "")
        blob = compact((row.get("description") or "") + " " + (row.get("example") or ""))
        if word and (word in blob or (len(word) >= 5 and word[:4] in blob)):
            n += 1
        elif row.get("description") and len(row["description"]) >= 18:
            n += 0
    return n


def parse_definitions(cues: list[dict], words: list[dict], theme: str, unit: int) -> list[dict]:
    by_cue = parse_definitions_by_cue(cues, words, theme, unit)
    by_blob = parse_definitions_by_blob(cues, words)
    cue_aligned = aligned_count(by_cue)
    blob_aligned = aligned_count(by_blob)
    # Cue walk follows spoken headword labels. Blob matches can look "aligned"
    # after leaking a headword into the wrong sentence.
    if cue_aligned >= 8:
        return by_cue
    cue_score = cue_aligned * 3 + definition_quality(by_cue)
    blob_score = blob_aligned * 3 + definition_quality(by_blob)
    chosen = by_cue if cue_score >= blob_score else by_blob
    if blob_aligned >= cue_aligned + 2:
        chosen = by_blob
    return chosen


LEMMA_RES = (
    re.compile(r"(?i)^(?:a|an|the)\s+([A-Za-z][A-Za-z'\-]*)\s+is\b"),
    re.compile(r"(?i)^to\s+([A-Za-z][A-Za-z'\-]*)\s+is\b"),
    re.compile(r"(?i)^when something(?: or someone)? is\s+([A-Za-z][A-Za-z'\-]*)\b"),
    re.compile(r"(?i)^([A-Za-z][A-Za-z'\-]*)\s+(?:is|are|means)\b"),
)


def lemma_from_description(desc: str) -> str:
    text = fold(desc or "").strip()
    for pat in LEMMA_RES:
        m = pat.search(text)
        if m:
            return m.group(1)
    return ""


def canonicalize_entry(word: str, description: str, example: str) -> tuple[str, str, str]:
    lemma = lemma_from_description(description)
    chosen = word
    lemma_key = compact(lemma)
    word_key = compact(word)
    if lemma and lemma_key != word_key and similar(lemma, word):
        chosen = lemma
    elif lemma and lemma_key.endswith(word_key) and len(lemma_key) >= len(word_key) + 3:
        chosen = lemma
    chosen = ALIASES.get(norm_word(chosen), chosen).lower()
    if chosen == "merry":
        description = (description or "").replace("Mary", "Merry").replace("mary", "merry")
        example = (example or "").replace("Mary", "Merry").replace("mary", "merry")
    if chosen == "carsick":
        description = re.sub(r"(?i)carcic", "carsick", description or "")
        example = re.sub(r"(?i)carcic", "carsick", example or "")
    if chosen == "heal":
        description = re.sub(r"(?i)\bheel\b", "heal", description or "")
        example = re.sub(r"(?i)\bheel\b", "heal", example or "")
    if chosen == "cent":
        description = re.sub(r"(?i)\bsent\b", "cent", description or "")
        example = re.sub(r"(?i)\bsent\b", "cent", example or "")
        description = re.sub(r"(?i)\bscent\b", "cent", description or "")
        example = re.sub(r"(?i)\bscent\b", "cent", example or "")
    return chosen, description, example


def extract_book(book: int) -> dict:
    assets = ROOT / "books" / f"book{book}" / "assets"
    cues = load_json(assets / "transcript_segments.json")
    offsets = load_json(assets / "track_offsets.json")
    grouped = group_tracks(cues)
    base = unit_base_index(offsets)
    entries = []

    for unit in range(1, 17):
        start_i = base + (unit - 1) * 5
        block = offsets[start_i : start_i + 5]
        if len(block) < 4:
            break
        tracks = [row["track"] for row in block]
        pairs = (
            (1, grouped.get(tracks[0], []), grouped.get(tracks[1], [])),
            (2, grouped.get(tracks[2], []), grouped.get(tracks[3], [])),
        )
        theme = collect_theme(pairs[0][1] + pairs[0][2], unit) or collect_theme(
            pairs[1][1] + pairs[1][2], unit
        )
        for part, list_cues, def_cues in pairs:
            list_words = parse_word_list(list_cues, theme=theme)
            def_heads = parse_def_heads(def_cues, theme, unit)
            words = choose_words(list_words, def_heads, def_cues)
            detailed = parse_definitions(def_cues, words, theme, unit)
            for item in detailed:
                word, description, example = canonicalize_entry(
                    item["word"],
                    item.get("description") or "",
                    item.get("example") or "",
                )
                key = compact(word) or "word"
                start = float(item.get("defStart") or item["listStart"])
                end = float(item.get("defEnd") or item["listEnd"])
                entries.append(
                    {
                        "id": f"b{book}_u{unit}p{part}_{key}",
                        "book": book,
                        "unit": unit,
                        "part": part,
                        "theme": theme,
                        "word": word.lower(),
                        "pos": "",
                        "description": description,
                        "example": example,
                        "audio": {
                            "start": round(start, 3),
                            "end": round(end, 3),
                            "listStart": round(float(item["listStart"]), 3),
                            "listEnd": round(float(item["listEnd"]), 3),
                        },
                        "track": item.get("defTrack") or item.get("listTrack"),
                        "listTrack": item.get("listTrack"),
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
        "book": book,
        "count": len(uniq),
        "withDescription": sum(1 for e in uniq if e["description"]),
        "words": uniq,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("book", nargs="?", type=int, choices=[1, 2, 3, 4])
    args = ap.parse_args()
    books = [args.book] if args.book else [1, 2, 3, 4]
    for n in books:
        data = extract_book(n)
        out = ROOT / "books" / f"book{n}" / "assets" / "vocab.json"
        if out.exists():
            try:
                prev = json.loads(out.read_text(encoding="utf-8"))
            except Exception:
                prev = {}
            by_id = {w.get("id"): w for w in prev.get("words") or [] if w.get("id")}
            kept = 0
            for item in data.get("words") or []:
                old = by_id.get(item.get("id"))
                if not old:
                    continue
                if old.get("zh"):
                    item["zh"] = old["zh"]
                    kept += 1
                if old.get("zhAudio"):
                    item["zhAudio"] = old["zhAudio"]
                if old.get("phonetic"):
                    item["phonetic"] = old["phonetic"]
                if old.get("phoneticUS"):
                    item["phoneticUS"] = old["phoneticUS"]
                if old.get("phoneticUK"):
                    item["phoneticUK"] = old["phoneticUK"]
            if kept:
                data["withZh"] = sum(1 for w in data["words"] if w.get("zh"))
        out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        missing = [
            f"U{w['unit']}{'上下'[w['part'] - 1]} {w['word']}"
            for w in data["words"]
            if not w["description"]
        ]
        weak = [
            f"U{w['unit']}{'上下'[w['part'] - 1]} {w['word']}:{(w['description'] or '')[:28]}"
            for w in data["words"]
            if (w["description"] and len(w["description"]) < 18)
            or (w["description"] and compact(w["word"]) not in compact(w["description"]) and len(w["description"]) < 40)
        ]
        odd = []
        for u in range(1, 17):
            for p in (1, 2):
                nwords = sum(1 for w in data["words"] if w["unit"] == u and w["part"] == p)
                if nwords != 10:
                    odd.append(f"U{u}{'上下'[p - 1]}={nwords}")
        print(
            f"book{n}: {data['count']} words, {data['withDescription']} with description, "
            f"missing={len(missing)} weak={len(weak)} -> {out}"
        )
        if odd:
            print("  odd counts:", ", ".join(odd[:12]))
        if missing[:10]:
            print("  missing:", ", ".join(missing[:10]))
        if weak[:8]:
            print("  weak:", " | ".join(weak[:8]))


if __name__ == "__main__":
    main()
