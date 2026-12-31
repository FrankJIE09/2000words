"""Attach American and British IPA to each vocab entry.

Primary source is Wiktionary (RP / General American). Missing entries fall
back to Britfone (UK) and ipa-dict (US). UK strings are rewritten to Oxford
Learner's Dictionary notation (e for DRESS, syllabic n/l, no ɛ).

Usage:
  python scripts/build_phonetic.py
  python scripts/build_phonetic.py --refresh
  python scripts/build_phonetic.py --oxford-uk
  python scripts/build_phonetic.py --oxford-uk --series 4000
"""
from __future__ import annotations

import argparse
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IPA_DIR = ROOT / "output" / "ipa"
WIKT_CACHE = IPA_DIR / "wiktionary_ipa.json"
OXFORD_CACHE = IPA_DIR / "oxford_uk.json"
US_URL = "https://raw.githubusercontent.com/open-dict-data/ipa-dict/master/data/en_US.txt"
UK_URL = "https://raw.githubusercontent.com/open-dict-data/ipa-dict/master/data/en_UK.txt"
BRITFONE_URL = "https://raw.githubusercontent.com/JoseLlarena/Britfone/master/britfone.main.3.0.1.csv"
USER_AGENT = "2000words-phonetic/1.0 (local study app; educational)"
WIKT_API = "https://en.wiktionary.org/w/api.php"

# Textbook senses the dictionaries miss or mis-tag.
OVERRIDES = {
    "august": {"US": "ˈɔɡəst", "UK": "ˈɔːɡəst"},
    "pe": {"US": "ˌpi ˈi", "UK": "ˌpiː ˈiː"},
    "p.e.": {"US": "ˌpi ˈi", "UK": "ˌpiː ˈiː"},
    "live": {"US": "ˈlɪv", "UK": "ˈlɪv"},
    "present": {"US": "priˈzent", "UK": "prɪˈzent"},
    "bow": {"US": "ˈbaʊ", "UK": "ˈbaʊ"},
    "record": {"US": "rɪˈkɔrd", "UK": "rɪˈkɔːd"},
    "content": {"US": "kənˈtent", "UK": "kənˈtent"},
    "refuse": {"US": "rɪˈfjuz", "UK": "rɪˈfjuːz"},
    "wind": {"US": "ˈwɪnd", "UK": "ˈwɪnd"},
    "fair": {"US": "ˈfer", "UK": "ˈfeə"},
    "offence": {"US": "əˈfens", "UK": "əˈfens"},
}

LOOKUP_ALIASES = {
    "pe": ["p.e.", "pe"],
    "cell phone": ["cell phone", "cellphone"],
    "guest house": ["guest house", "guesthouse"],
    "takeout": ["takeout", "take-out", "take out"],
    "offence": ["offence", "offense"],
    "cafe": ["cafe", "café"],
    "t-shirt": ["T-shirt", "t-shirt", "tshirt", "tee-shirt"],
}

UK_SPELLING = {
    "traveler": "traveller",
    "humor": "humour",
    "realize": "realise",
    "armor": "armour",
    "chili": "chilli",
    "omelet": "omelette",
    "pajamas": "pyjamas",
    "jewelry": "jewellery",
    "cozy": "cosy",
}

US_SPELLING = {
    "offence": "offense",
}

UK_ACCENTS = {
    "rp",
    "uk",
    "british",
    "received pronunciation",
    "england",
    "ssb",
    "ssbe",
}
US_ACCENTS = {
    "ga",
    "genam",
    "us",
    "general american",
    "canada",
    "ca",
}
SKIP_ACCENTS = {
    "indic",
    "philippines",
    "scotland",
    "north india",
    "south india",
    "northumbria",
    "northumbrian",
    "au",
    "australia",
    "nz",
    "wales",
    "ireland",
    "ie",
    "ni",
    "mle",
    "nonstandard",
    "archaic",
    "obsolete",
    "dialectal",
}

VOWELS = set("aeiouɑɒɔəɛɪʊʌɜæɐɨᵿæɑɔuiyɚɝɞɵɘɤ")
CONSONANTS = set("pbtdkgɡfvθðszʃʒhmnlrɹɫjwŋʧʤxɣʍʔɕʑɾʀχ")
LEGAL_ONSETS = {
    "p", "b", "t", "d", "k", "g", "ɡ", "f", "v", "θ", "ð", "s", "z", "ʃ", "ʒ",
    "h", "m", "n", "l", "r", "w", "j", "tʃ", "dʒ", "ʧ", "ʤ",
    "pl", "bl", "kl", "gl", "ɡl", "fl", "sl",
    "pr", "br", "tr", "dr", "kr", "gr", "ɡr", "fr", "θr", "ʃr",
    "pj", "bj", "tj", "dj", "kj", "gj", "ɡj", "fj", "vj", "θj", "sj", "zj", "hj",
    "mj", "nj", "lj",
    "tw", "dw", "kw", "gw", "ɡw", "sw", "θw",
    "sp", "st", "sk", "sf", "sm", "sn",
    "spl", "spr", "str", "skr", "skw",
}


def request_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8"))


def download(url: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        path.write_bytes(resp.read())


def vocab_paths(series: str = "2000") -> list[tuple[int, Path]]:
    if series == "4000":
        return [
            (book, ROOT / "books" / "eew4000" / f"book{book}" / "assets" / "vocab.json")
            for book in (1, 2, 3, 4, 5, 6)
        ]
    return [
        (book, ROOT / "books" / f"book{book}" / "assets" / "vocab.json")
        for book in (1, 2, 3, 4)
    ]


def vocab_words(series: str = "2000") -> list[str]:
    words = []
    seen = set()
    paths = vocab_paths("2000") + (vocab_paths("4000") if series == "4000" else [])
    if series == "2000":
        paths = vocab_paths("2000")
    for _book, path in paths:
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        for item in data.get("words") or []:
            word = str(item.get("word") or "").strip()
            key = word.lower()
            if word and key not in seen:
                seen.add(key)
                words.append(word)
    return words


def wiki_titles_for(words: list[str]) -> list[str]:
    titles = []
    seen = set()
    extras = []
    for word in words:
        extras.append(word)
        key = word.lower()
        extras.extend(LOOKUP_ALIASES.get(key, []))
        if key in UK_SPELLING:
            extras.append(UK_SPELLING[key])
        if key in US_SPELLING:
            extras.append(US_SPELLING[key])
        extras.append(word[:1].upper() + word[1:] if word else word)
        extras.extend(part for part in re.split(r"[\s\-]+", word) if part and len(part) > 1)
        extras.extend(part[:1].upper() + part[1:] for part in re.split(r"[\s\-]+", word) if part and len(part) > 1)
    for title in extras:
        key = title.strip()
        if key and key not in seen:
            seen.add(key)
            titles.append(key)
    return titles


def page_wikitext(page: dict) -> str:
    revs = page.get("revisions") or []
    if not revs:
        return ""
    slots = revs[0].get("slots") or {}
    main = slots.get("main") or {}
    return main.get("content") or revs[0].get("content") or ""


def fetch_wiktionary(titles: list[str], refresh: bool = False) -> dict[str, str]:
    IPA_DIR.mkdir(parents=True, exist_ok=True)
    cache = {}
    if WIKT_CACHE.exists() and not refresh:
        try:
            cache = json.loads(WIKT_CACHE.read_text(encoding="utf-8"))
        except Exception:
            cache = {}
    missing = []
    for title in titles:
        cached = cache.get(title.lower())
        if not cached:
            missing.append(title)
            continue
        if "{{IPA|en" not in cached and title != title.lower():
            missing.append(title)
    print(f"wiktionary cache {len(cache)}, fetch {len(missing)}")
    for i in range(0, len(missing), 40):
        batch = missing[i : i + 40]
        query = urllib.parse.urlencode(
            {
                "action": "query",
                "titles": "|".join(batch),
                "prop": "revisions",
                "rvprop": "content",
                "rvslots": "main",
                "redirects": "1",
                "format": "json",
                "formatversion": "2",
            }
        )
        url = f"{WIKT_API}?{query}"
        data = None
        for attempt in range(8):
            try:
                data = request_json(url)
                break
            except urllib.error.HTTPError as exc:
                if attempt == 7:
                    raise
                wait = 20.0 * (attempt + 1) if exc.code == 429 else 3.0 * (attempt + 1)
                print("  retry", batch[0], exc, f"wait {wait:.0f}s")
                time.sleep(wait)
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                if attempt == 7:
                    raise
                print("  retry", batch[0], exc)
                time.sleep(3.0 * (attempt + 1))
        if data is None:
            data = {"query": {"pages": []}}
        pages = {}
        for page in data.get("query", {}).get("pages") or []:
            key = str(page.get("title") or "").lower()
            prev = pages.get(key)
            if not prev:
                pages[key] = page
                continue
            prev_text = page_wikitext(prev)
            new_text = page_wikitext(page)
            if "{{IPA|en" in new_text and "{{IPA|en" not in prev_text:
                pages[key] = page
        redirects = {
            str(item.get("from") or ""): str(item.get("to") or "")
            for item in data.get("query", {}).get("redirects") or []
        }
        normalized = {
            str(item.get("from") or ""): str(item.get("to") or "")
            for item in data.get("query", {}).get("normalized") or []
        }
        for title in batch:
            key = title.lower()
            target = title
            target = normalized.get(target, target)
            target = redirects.get(target, target)
            page = pages.get(str(target).lower()) or pages.get(key)
            text = page_wikitext(page or {})
            old = cache.get(key, "")
            if not text:
                if key not in cache:
                    cache[key] = ""
                continue
            if not old or ("{{IPA|en" not in old):
                cache[key] = text
            elif "{{IPA|en" in text and "{{IPA|en" not in old:
                cache[key] = text
        print(f"  fetched {min(i + 40, len(missing))}/{len(missing)}")
        if (i // 40) % 8 == 7:
            WIKT_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        time.sleep(0.8)
    empty_titles = [title for title in titles if not cache.get(title.lower())]
    for title in empty_titles:
        query = urllib.parse.urlencode(
            {
                "action": "query",
                "titles": title,
                "prop": "revisions",
                "rvprop": "content",
                "rvslots": "main",
                "redirects": "1",
                "format": "json",
                "formatversion": "2",
            }
        )
        try:
            data = request_json(f"{WIKT_API}?{query}")
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                time.sleep(25)
                try:
                    data = request_json(f"{WIKT_API}?{query}")
                except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, urllib.error.HTTPError):
                    continue
            else:
                continue
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            continue
        pages = data.get("query", {}).get("pages") or []
        text = page_wikitext(pages[0] if pages else {})
        if text:
            cache[title.lower()] = text
        time.sleep(0.2)
    if empty_titles:
        print(f"  retried empty {len(empty_titles)}")
    WIKT_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return cache


ALT_TEMPLATE_NAMES = (
    "also",
    "alter",
    "alt form",
    "alt form of",
    "alternative form of",
    "alternative spelling of",
    "standard spelling of",
)


def alias_titles_from_text(text: str) -> list[str]:
    found = []
    english = english_wikitext(text) or text
    for name in ALT_TEMPLATE_NAMES:
        for template in extract_templates(english if name != "also" else text, name):
            args = split_template_args(template)
            for arg in args[1:]:
                title = arg.strip()
                if title.lower() in {"en", "us", "uk", "from"}:
                    continue
                if re.fullmatch(r"[A-Za-z][A-Za-z'\-]*(?: [A-Za-z][A-Za-z'\-]*){0,2}", title or ""):
                    found.append(title)
    return found


def follow_wiktionary_aliases(cache: dict[str, str], words: list[str], refresh: bool = False) -> dict[str, str]:
    extras = []
    seen = set()
    keys = []
    for word in words:
        keys.append(word.lower())
        keys.extend(alias.lower() for alias in LOOKUP_ALIASES.get(word.lower(), []))
        if word.lower() in UK_SPELLING:
            keys.append(UK_SPELLING[word.lower()])
    for key in keys:
        for title in alias_titles_from_text(cache.get(key, "")):
            if title not in seen:
                seen.add(title)
                extras.append(title)
    if not extras:
        return cache
    print(f"wiktionary alias titles {len(extras)}")
    return fetch_wiktionary(extras, refresh=refresh)


def english_wikitext(text: str) -> str:
    if not text:
        return ""
    chunks = []
    current = []
    in_english = False
    for line in text.splitlines():
        if re.match(r"^==[^=].*[^=]==$", line) or re.match(r"^==[^=]+==$", line):
            if in_english and current:
                chunks.append("\n".join(current))
            in_english = line.strip() == "==English=="
            current = []
            continue
        if in_english:
            current.append(line)
    if in_english and current:
        chunks.append("\n".join(current))
    return "\n".join(chunks)


def extract_templates(text: str, name: str) -> list[str]:
    found = []
    needle = "{{" + name
    start = 0
    while True:
        i = text.find(needle, start)
        if i < 0:
            break
        if i + len(needle) < len(text) and text[i + len(needle)] not in "| \n}":
            start = i + len(needle)
            continue
        depth = 0
        j = i
        while j < len(text) - 1:
            pair = text[j : j + 2]
            if pair == "{{":
                depth += 1
                j += 2
                continue
            if pair == "}}":
                depth -= 1
                j += 2
                if depth == 0:
                    found.append(text[i:j])
                    break
                continue
            j += 1
        start = i + 2
    return found


def split_template_args(template: str) -> list[str]:
    inner = template[2:-2]
    args = []
    buf = []
    depth = 0
    i = 0
    while i < len(inner):
        pair = inner[i : i + 2]
        if pair == "{{":
            depth += 1
            buf.append(pair)
            i += 2
            continue
        if pair == "}}":
            depth = max(0, depth - 1)
            buf.append(pair)
            i += 2
            continue
        if inner[i] == "|" and depth == 0:
            args.append("".join(buf).strip())
            buf = []
            i += 1
            continue
        buf.append(inner[i])
        i += 1
    args.append("".join(buf).strip())
    return args


def accent_tokens(raw: str) -> set[str]:
    text = raw.lower()
    text = text.replace("_", " ").replace("|", " ")
    parts = re.split(r"[,;/]| and ", text)
    tokens = set()
    for part in parts:
        piece = part.strip()
        if not piece:
            continue
        tokens.add(piece)
        tokens.update(piece.split())
    return tokens


def classify_accents(tokens: set[str]) -> str:
    if not tokens:
        return "any"
    blob = " ".join(sorted(tokens))
    if tokens & SKIP_ACCENTS and not (tokens & UK_ACCENTS) and not (tokens & US_ACCENTS) and " us" not in f" {blob}":
        return "skip"
    uk = bool(tokens & UK_ACCENTS) or " uk" in f" {blob}" or "british" in blob
    us = bool(tokens & US_ACCENTS) or bool(re.search(r"\bus\b", blob))
    if uk and us:
        return "both"
    if uk:
        return "uk"
    if us:
        return "us"
    if tokens & SKIP_ACCENTS:
        return "skip"
    return "any"


def accent_rank(tokens: set[str], accent: str) -> int:
    blob = " ".join(sorted(tokens))
    if accent == "UK":
        if "rp" in tokens or "received pronunciation" in tokens:
            return 0
        if tokens & UK_ACCENTS:
            return 1
        return 2
    if "ga" in tokens or "genam" in tokens or "general american" in tokens:
        return 0
    if re.search(r"\bus\b", blob) and "southern us" not in blob:
        return 1
    if "us" in blob:
        return 2
    if "canada" in tokens or "ca" in tokens:
        return 3
    return 4


def is_fragment(ipa: str) -> bool:
    body = ipa.strip().strip("/[]")
    return (not body) or body.startswith("-") or body.endswith("-") or body.endswith("–")


def clean_ipa_candidate(raw: str) -> str:
    text = raw.strip()
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\{\{[^}]+\}\}", "", text)
    text = text.strip()
    if "http" in text.lower() or "www." in text.lower():
        return ""
    if text.startswith("[") and text.endswith("]"):
        return ""
    if not (text.startswith("/") and text.endswith("/")):
        if "/" in text:
            m = re.search(r"/([^/]+)/", text)
            text = f"/{m.group(1)}/" if m else ""
        else:
            return ""
    if is_fragment(text):
        return ""
    return text


def parse_wiktionary_ipa(wikitext: str) -> dict[str, str]:
    english = english_wikitext(wikitext)
    ranked = {"UK": [], "US": []}
    unlabeled = []
    for template in extract_templates(english, "IPA"):
        args = split_template_args(template)
        if not args or args[0] != "IPA":
            continue
        if len(args) < 2 or args[1] != "en":
            continue
        primary: set[str] = set()
        secondary: set[str] = set()
        readings = []
        for arg in args[2:]:
            low = arg.lower()
            if low.startswith("aa="):
                continue
            if low.startswith("a2="):
                secondary |= accent_tokens(arg.split("=", 1)[1])
                continue
            if low.startswith("a="):
                primary |= accent_tokens(arg.split("=", 1)[1])
                continue
            if arg.startswith("<a:") or arg.startswith("<a|"):
                inner = re.sub(r"^<a[:|]", "", arg).rstrip(">")
                primary |= accent_tokens(inner)
                continue
            ipa = clean_ipa_candidate(arg)
            if ipa:
                readings.append(ipa)
        if not readings:
            continue
        kind = classify_accents(primary)
        if kind == "skip":
            continue
        first = readings[0]
        extra = readings[1:]
        if kind in {"uk", "both"}:
            ranked["UK"].append((accent_rank(primary, "UK"), first))
        if kind in {"us", "both"}:
            ranked["US"].append((accent_rank(primary, "US"), first))
        if kind == "any":
            unlabeled.append(first)
        if extra and secondary:
            extra_kind = classify_accents(secondary)
            if extra_kind in {"us", "both"}:
                ranked["US"].append((accent_rank(secondary, "US"), extra[0]))
            if extra_kind in {"uk", "both"}:
                ranked["UK"].append((accent_rank(secondary, "UK"), extra[0]))
    for template in extract_templates(english, "audio"):
        args = split_template_args(template)
        ipa = ""
        accents: set[str] = set()
        for arg in args[1:]:
            if arg.upper().startswith("IPA="):
                ipa = clean_ipa_candidate(arg.split("=", 1)[1])
            if arg.lower().startswith("a="):
                accents |= accent_tokens(arg.split("=", 1)[1])
            nested = re.search(r"\{\{a\|([^}]+)\}\}", arg)
            if nested:
                accents |= accent_tokens(nested.group(1).replace("|", " "))
        if not ipa:
            continue
        kind = classify_accents(accents)
        if kind in {"uk", "both"}:
            ranked["UK"].append((accent_rank(accents, "UK"), ipa))
        if kind in {"us", "both"}:
            ranked["US"].append((accent_rank(accents, "US"), ipa))
        if kind == "any":
            unlabeled.append(ipa)
    def best(accent: str) -> str:
        rows = sorted(ranked[accent], key=lambda item: item[0])
        if rows:
            return rows[0][1]
        return unlabeled[0] if unlabeled else ""
    return {"UK": best("UK"), "US": best("US")}


def strip_optional(text: str) -> str:
    # Keep optional phonemes, drop the parentheses: juː(ə)l -> juːəl
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r"\(([^()]*)\)", r"\1", text)
    return text


_OXFORD_UK: dict[str, str] | None = None
UK_VOWELS = set("aeiouɑɒɔəɛɪʊʌɜæɐɨᵿæɑɔuiyɚɝɞɵɘɤiːuːɑːɔːɜː")
SYLLABIC_L_BEFORE = set("tpbkɡfvszʃʒmnðθ")
KEEP_SCHWA_TN = {
    "mountain",
    "fountain",
    "eastern",
    "western",
    "metropolitan",
    "cosmopolitan",
}
KEEP_SCHWA_DN = {
    "london",
    "abandon",
    "abandonment",
}


def load_oxford_uk_map() -> dict[str, str]:
    global _OXFORD_UK
    if _OXFORD_UK is not None:
        return _OXFORD_UK
    table: dict[str, str] = {}
    if OXFORD_CACHE.exists():
        try:
            raw = json.loads(OXFORD_CACHE.read_text(encoding="utf-8"))
        except Exception:
            raw = {}
        for key, row in (raw or {}).items():
            if isinstance(row, dict):
                bre = str(row.get("bre") or "").strip()
                ok = bool(row.get("ok")) and bool(bre)
            else:
                bre = str(row or "").strip()
                ok = bool(bre)
            if ok:
                table[str(key).lower()] = bre
    _OXFORD_UK = table
    return table


def oxford_bre_for(word: str) -> str:
    key = (word or "").strip().lower()
    if not key:
        return ""
    table = load_oxford_uk_map()
    if key in table:
        return table[key]
    for alt in (
        key.replace("-", " "),
        key.replace(" ", "-"),
        key.replace(" ", ""),
        key.replace("-", ""),
    ):
        if alt in table:
            return table[alt]
    return ""


def normalize_oxford_bre(raw: str) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    text = text.split(",")[0].strip()
    match = re.search(r"/([^/]+)/", text)
    if match:
        text = match.group(1)
    else:
        text = text.strip("/[]")
    text = text.replace("(r)", "").replace("(r̩)", "")
    text = re.sub(r"\(([^()]*)\)", "", text)
    text = strip_optional(text)
    text = (
        text.replace(".", "")
        .replace("͡", "")
        .replace("͜", "")
        .replace("̯", "")
        .replace("̩", "")
        .replace("ˈˈ", "ˈ")
        .replace("ɹ", "r")
        .replace("ɫ", "l")
        .replace("g", "ɡ")
        .replace("ɛ", "e")
    )
    text = re.sub(r"\s+", " ", text).strip()
    return f"/{text}/" if text else ""


def repair_uk_americanisms(text: str) -> str:
    text = (
        text.replace("æ̞", "æ")
        .replace("æ̝", "æ")
        .replace("ɑj", "aɪ")
        .replace("ɛj", "eɪ")
        .replace("ej", "eɪ")
        .replace("oʊ", "əʊ")
        .replace("ʉw", "uː")
        .replace("ʉ", "uː")
        .replace("ɵː", "ʊə")
        .replace("ɵ", "ʊ")
        .replace("ᵿ", "ʊ")
        .replace("ɚ", "ə")
        .replace("ɝ", "ɜː")
        .replace("ä", "a")
        .replace("ʰ", "")
        .replace("̞", "")
        .replace("̝", "")
    )
    # Non-rhotic RP: drop r after a vowel before a consonant or at the end.
    text = re.sub(r"ɑːr(?![aeiouɑɒɔəɛɪʊʌɜæɐɨ])", "ɑː", text)
    text = re.sub(r"ɔːr(?![aeiouɑɒɔəɛɪʊʌɜæɐɨ])", "ɔː", text)
    text = re.sub(r"ɜːr(?![aeiouɑɒɔəɛɪʊʌɜæɐɨ])", "ɜː", text)
    text = re.sub(r"ɑr(?![aeiouɑɒɔəɛɪʊʌɜæɐɨː])", "ɑː", text)
    text = re.sub(r"ɔr(?![aeiouɑɒɔəɛɪʊʌɜæɐɨː])", "ɔː", text)
    text = re.sub(r"ɜr(?![aeiouɑɒɔəɛɪʊʌɜæɐɨː])", "ɜː", text)
    text = re.sub(r"ɪər(?![aeiouɑɒɔəɛɪʊʌɜæɐɨ])", "ɪə", text)
    text = re.sub(r"eər(?![aeiouɑɒɔəɛɪʊʌɜæɐɨ])", "eə", text)
    text = re.sub(r"ʊər(?![aeiouɑɒɔəɛɪʊʌɜæɐɨ])", "ʊə", text)
    text = re.sub(r"ər(?![aeiouɑɒɔəɛɪʊʌɜæɐɨ])", "ə", text)
    # Short American LOT vowel copied into UK.
    text = re.sub(r"ɑ(?!ː)", "ɒ", text)
    return text


def apply_syllabic_l(text: str, word: str = "") -> str:
    chars = list(text)
    out = []
    i = 0
    while i < len(chars):
        if (
            chars[i] == "ə"
            and i + 1 < len(chars)
            and chars[i + 1] == "l"
            and out
            and out[-1] in SYLLABIC_L_BEFORE
        ):
            nxt = chars[i + 2] if i + 2 < len(chars) else ""
            # Keep FOOT vowel words like pull /pʊl/; only drop schwa in syllabic -le/-al.
            if out[-1] == "p" and word and not re.search(r"(?:ple|pel|pal|pple)$", word.lower()):
                out.append(chars[i])
                i += 1
                continue
            if nxt in {"", " ", "z", "s", "d"} or nxt not in UK_VOWELS:
                out.append("l")
                i += 2
                continue
        out.append(chars[i])
        i += 1
    return "".join(out)


def apply_syllabic_n(text: str, word: str = "") -> str:
    key = (word or "").strip().lower()
    # Oxford learner UK: nation /ˈneɪʃn/, vision /ˈvɪʒn/. Keep /dʒən/.
    text = text.replace("ʃən", "ʃn")
    text = re.sub(r"(?<!d)ʒən", "ʒn", text)
    # Endings Oxford writes with syllabic n.
    def repl_end(src: str, dst: str, keep: set[str]) -> str:
        if key in keep:
            return src
        return re.sub(dst[0], dst[1], src)

    if key not in KEEP_SCHWA_TN and not key.endswith(("eastern", "western")):
        text = re.sub(r"tən(?=$| |z$|z )", "tn", text)
    if key not in KEEP_SCHWA_DN and not key.endswith("london"):
        # sudden/garden/hidden; keep abandon/london.
        if key.endswith(("den", "don")) or key in {"garden", "sudden", "hidden", "wooden", "burden"}:
            text = re.sub(r"dən(?=$| |z$|z )", "dn", text)
        elif key in {"garden", "sudden", "hidden"}:
            text = re.sub(r"dən(?=$| |z$|z )", "dn", text)
    if key.endswith(("son", "sen", "sten", "zon", "zen")) or key in {
        "listen",
        "lesson",
        "person",
        "prison",
        "season",
        "reason",
        "citizen",
        "dozen",
        "frozen",
        "horizon",
        "raisin",
    }:
        text = re.sub(r"[sz]ən(?=$| |z$|z )", lambda m: m.group(0)[0] + "n", text)
    if key.endswith(("ven", "van")) or key in {"even", "seven", "heaven", "eleven", "govern"}:
        text = re.sub(r"vən(?=$| |z$|z )", "vn", text)
    if key == "often":
        text = re.sub(r"fən(?=$| |z$|z )", "fn", text)
    return text


def oxford_uk_ipa(raw: str, word: str = "") -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    key = (word or "").strip().lower()
    if key in OVERRIDES:
        return normalize_oxford_bre(OVERRIDES[key]["UK"])
    cached = oxford_bre_for(word) if word else ""
    if cached:
        return normalize_oxford_bre(cached)
    text = text.split(",")[0].strip().strip("/[]")
    text = text.replace("(r)", "")
    text = strip_optional(text)
    text = (
        text.replace(".", "")
        .replace("͡", "")
        .replace("͜", "")
        .replace("̯", "")
        .replace("̩", "")
        .replace("ˈˈ", "ˈ")
        .replace("ɹ", "r")
        .replace("ɫ", "l")
        .replace("ɐ", "ə")
        .replace("ʧ", "tʃ")
        .replace("ʤ", "dʒ")
        .replace("g", "ɡ")
        .replace("ɛː", "eə")
        .replace("eː", "eə")
        .replace("ɛ", "e")
    )
    text = repair_uk_americanisms(text)
    parts = []
    tokens = text.split(" ")
    word_parts = re.split(r"[\s\-]+", word.strip()) if word else []
    for i, token in enumerate(tokens):
        piece_word = word_parts[i] if i < len(word_parts) else (word if len(tokens) == 1 else "")
        token = apply_syllabic_l(token, piece_word)
        token = apply_syllabic_n(token, piece_word)
        parts.append(token)
    text = " ".join(p for p in parts if p)
    text = re.sub(r"\s+", " ", text).strip()
    return f"/{text}/" if text else ""


def learner_ipa(raw: str, accent: str, word: str = "") -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    if accent == "UK":
        return oxford_uk_ipa(text, word)
    text = text.split(",")[0].strip().strip("/[]")
    text = strip_optional(text)
    text = (
        text.replace(".", "")
        .replace("͡", "")
        .replace("͜", "")
        .replace("̯", "")
        .replace("ˈˈ", "ˈ")
        .replace("ɹ", "r")
        .replace("ɫ", "l")
        .replace("ɐ", "ə")
        .replace("ʧ", "tʃ")
        .replace("ʤ", "dʒ")
        .replace("g", "ɡ")
    )
    if accent == "US":
        text = text.replace("ɝ", "ɜr").replace("ɚ", "ər")
    text = re.sub(r"\s+", " ", text).strip()
    return f"/{text}/" if text else ""


def longest_legal_onset(cluster: str) -> str:
    cluster = cluster.replace("g", "ɡ")
    for i in range(len(cluster)):
        piece = cluster[i:]
        if piece in LEGAL_ONSETS:
            return piece
    return cluster[-1:] if cluster else ""


def move_stress_to_onset(raw: str) -> str:
    text = (raw or "").strip().strip("/")
    if not text:
        return ""
    text = text.replace("ɹ", "r").replace("ɐ", "ə").replace("g", "ɡ")
    chars = list(text)
    i = 0
    while i < len(chars):
        if chars[i] not in "ˈˌ":
            i += 1
            continue
        mark = chars[i]
        # Only move marks that sit immediately before a vowel.
        nxt = chars[i + 1] if i + 1 < len(chars) else ""
        if nxt not in VOWELS:
            i += 1
            continue
        j = i - 1
        cluster = []
        while j >= 0 and chars[j] not in VOWELS and chars[j] not in "ˈˌ ":
            cluster.append(chars[j])
            j -= 1
        cluster = "".join(reversed(cluster))
        onset = longest_legal_onset(cluster)
        if not onset:
            i += 1
            continue
        start = i - len(onset)
        if start < 0:
            i += 1
            continue
        # Remove the old mark and insert it before the onset.
        del chars[i]
        chars.insert(start, mark)
        i = start + len(onset) + 2
    return "".join(chars)


def ensure_fallback_files() -> tuple[Path, Path, Path]:
    IPA_DIR.mkdir(parents=True, exist_ok=True)
    us_path = IPA_DIR / "en_US.txt"
    uk_path = IPA_DIR / "en_UK.txt"
    brit_path = IPA_DIR / "britfone.main.3.0.1.csv"
    if not us_path.exists() or us_path.stat().st_size < 1000:
        print("downloading en_US.txt")
        download(US_URL, us_path)
    if not uk_path.exists() or uk_path.stat().st_size < 1000:
        print("downloading en_UK.txt")
        download(UK_URL, uk_path)
    if not brit_path.exists() or brit_path.stat().st_size < 1000:
        print("downloading britfone")
        download(BRITFONE_URL, brit_path)
    return us_path, uk_path, brit_path


def load_us_table(path: Path) -> dict[str, str]:
    table: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "\t" not in line:
            continue
        word, phonetic = line.split("\t", 1)
        key = word.strip().lower()
        readings = [p.strip() for p in phonetic.split(",") if p.strip()]
        if not key or not readings or key in table:
            continue
        # Prefer the longest complete reading, not a truncated first variant.
        best = max(readings, key=lambda item: len(item.strip("/")))
        table[key] = best
    return table


def load_britfone(path: Path) -> dict[str, str]:
    table: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "," not in line or line.startswith("#"):
            continue
        word, phonetic = line.split(",", 1)
        key = word.split("(")[0].replace("_", " ").strip().lower()
        phones = phonetic.strip()
        if not key or not phones or key in table:
            continue
        joined = phones.replace(" ", "")
        table[key] = "/" + move_stress_to_onset(joined) + "/"
    return table


def lookup_simple(table: dict[str, str], word: str) -> str:
    key = word.strip().lower()
    cands = [key, key.replace("-", " "), key.replace("-", ""), key.replace(" ", ""), key.replace(" ", "-")]
    for cand in cands:
        if cand in table:
            return table[cand]
    return ""


def closed_compound_parts(word: str, lexicon: set[str]) -> list[str]:
    key = re.sub(r"[^a-z]", "", word.lower())
    if len(key) < 6:
        return []
    hits = []
    for i in range(3, len(key) - 2):
        left, right = key[:i], key[i:]
        if left in lexicon and right in lexicon:
            hits.append((left, right))
    if not hits:
        return []
    hits.sort(key=lambda pair: (min(len(pair[0]), len(pair[1])), len(pair[0]) + len(pair[1])), reverse=True)
    return [hits[0][0], hits[0][1]]


def wiki_lookup(cache: dict[str, str], word: str, accent: str) -> str:
    key = word.strip().lower()
    titles = []
    if accent == "UK" and key in UK_SPELLING:
        titles.append(UK_SPELLING[key])
    if accent == "US" and key in US_SPELLING:
        titles.append(US_SPELLING[key])
    titles.append(word)
    if word:
        titles.append(word[:1].upper() + word[1:])
    titles.extend(LOOKUP_ALIASES.get(key, []))
    seen = set()
    i = 0
    while i < len(titles):
        title = titles[i]
        i += 1
        low = title.lower()
        if low in seen:
            continue
        seen.add(low)
        text = cache.get(low, "")
        parsed = parse_wiktionary_ipa(text)
        hit = parsed.get(accent) or ""
        if hit:
            return hit
        titles.extend(alias_titles_from_text(text))
    return ""


def resolve_word(
    word: str,
    accent: str,
    cache: dict[str, str],
    brit: dict[str, str],
    us_table: dict[str, str],
    book: int,
    uk_table: dict[str, str] | None = None,
    lexicon: set[str] | None = None,
) -> str:
    key = word.strip().lower()
    uk_table = uk_table or {}
    lexicon = lexicon or set()
    if book == 3 and key == "fair":
        return OVERRIDES["fair"][accent]
    if key in OVERRIDES:
        return OVERRIDES[key][accent]
    hit = wiki_lookup(cache, word, accent)
    if hit:
        return hit
    parts = [p for p in re.split(r"[\s\-]+", key) if p]
    joined = join_resolved_parts(parts, accent, cache, brit, us_table, book, uk_table, lexicon)
    if joined:
        return joined
    if accent == "UK":
        fallback = lookup_simple(brit, word)
        if not fallback and key in UK_SPELLING:
            fallback = lookup_simple(brit, UK_SPELLING[key])
        if fallback:
            return fallback
    else:
        fallback = lookup_simple(us_table, word)
        if not fallback and key in US_SPELLING:
            fallback = lookup_simple(us_table, US_SPELLING[key])
        if fallback:
            return fallback
    if accent == "UK":
        repaired = lookup_simple(uk_table, word)
        if not repaired and key in UK_SPELLING:
            repaired = lookup_simple(uk_table, UK_SPELLING[key])
        if repaired:
            return "/" + move_stress_to_onset(repaired.strip("/")) + "/"
    closed = closed_compound_parts(key, lexicon)
    return join_resolved_parts(closed, accent, cache, brit, us_table, book, uk_table, lexicon)


def join_resolved_parts(
    parts: list[str],
    accent: str,
    cache: dict[str, str],
    brit: dict[str, str],
    us_table: dict[str, str],
    book: int,
    uk_table: dict[str, str],
    lexicon: set[str],
) -> str:
    if len(parts) < 2:
        return ""
    phones = []
    for part in parts:
        if len(part) <= 1:
            continue
        piece = resolve_word(part, accent, cache, brit, us_table, book, uk_table, lexicon)
        if not piece:
            return ""
        phones.append(piece.strip("/"))
    if len(phones) < 2:
        return ""
    return "/" + " ".join(phones) + "/"


def merge_book(
    book: int,
    cache: dict[str, str],
    brit: dict[str, str],
    us_table: dict[str, str],
    uk_table: dict[str, str],
    lexicon: set[str],
    series: str = "2000",
) -> dict:
    if series == "4000":
        vocab_path = ROOT / "books" / "eew4000" / f"book{book}" / "assets" / "vocab.json"
    else:
        vocab_path = ROOT / "books" / f"book{book}" / "assets" / "vocab.json"
    data = json.loads(vocab_path.read_text(encoding="utf-8"))
    missing_us = []
    missing_uk = []
    sources = {"wiki": 0, "fallback": 0}
    for item in data.get("words") or []:
        word = item.get("word") or ""
        us_raw = resolve_word(word, "US", cache, brit, us_table, book, uk_table, lexicon)
        uk_raw = resolve_word(word, "UK", cache, brit, us_table, book, uk_table, lexicon)
        us = learner_ipa(us_raw, "US")
        uk = learner_ipa(uk_raw, "UK", word)
        item["phoneticUS"] = us
        item["phoneticUK"] = uk
        item["phonetic"] = us or uk
        wiki_us = wiki_lookup(cache, word, "US")
        wiki_uk = wiki_lookup(cache, word, "UK")
        if wiki_us and wiki_uk:
            sources["wiki"] += 1
        else:
            sources["fallback"] += 1
        if not us:
            missing_us.append(word)
        if not uk:
            missing_uk.append(word)
    data["withPhonetic"] = sum(1 for w in data["words"] if w.get("phoneticUS") and w.get("phoneticUK"))
    vocab_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "book": book,
        "count": len(data["words"]),
        "withPhonetic": data["withPhonetic"],
        "missingUS": missing_us,
        "missingUK": missing_uk,
        "wikiBoth": sources["wiki"],
        "fallback": sources["fallback"],
    }


def refresh_notebooks(series: str = "2000") -> None:
    books = (1, 2, 3, 4, 5, 6) if series == "4000" else (1, 2, 3, 4)
    for book in books:
        if series == "4000":
            vocab_path = ROOT / "books" / "eew4000" / f"book{book}" / "assets" / "vocab.json"
            nb_path = ROOT / "notebooks" / f"eew4000-book{book}.json"
        else:
            vocab_path = ROOT / "books" / f"book{book}" / "assets" / "vocab.json"
            nb_path = ROOT / "notebooks" / f"book{book}.json"
        if not nb_path.exists():
            continue
        vocab = json.loads(vocab_path.read_text(encoding="utf-8"))
        by_id = {item.get("id"): item for item in vocab.get("words") or [] if item.get("id")}
        notebook = json.loads(nb_path.read_text(encoding="utf-8"))
        changed = 0
        for item in notebook.get("words") or []:
            src = by_id.get(item.get("id"))
            if not src:
                continue
            for field in ("phonetic", "phoneticUS", "phoneticUK"):
                if src.get(field) and item.get(field) != src.get(field):
                    item[field] = src[field]
                    changed += 1
        if changed:
            nb_path.write_text(json.dumps(notebook, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        label = f"4000 book{book}" if series == "4000" else f"book{book}"
        print(f"notebook {label}: updated {changed} phonetic fields")


def self_check(cache: dict[str, str]) -> None:
    samples = ["vocabulary", "hotel", "university", "around", "arrive", "tablet"]
    print("sample IPA")
    for word in samples:
        parsed = parse_wiktionary_ipa(cache.get(word, ""))
        print(
            f"  {word}: UK {learner_ipa(parsed.get('UK', ''), 'UK', word)}  "
            f"US {learner_ipa(parsed.get('US', ''), 'US')}"
        )


def apply_oxford_uk(series: str = "2000") -> None:
    """Rewrite existing phoneticUK values without changing phoneticUS."""
    global _OXFORD_UK
    _OXFORD_UK = None
    load_oxford_uk_map()
    books = vocab_paths(series)
    changed_total = 0
    kept_total = 0
    for book, vocab_path in books:
        data = json.loads(vocab_path.read_text(encoding="utf-8"))
        changed = 0
        for item in data.get("words") or []:
            word = item.get("word") or ""
            old = item.get("phoneticUK") or ""
            new = oxford_uk_ipa(old, word)
            if new and new != old:
                item["phoneticUK"] = new
                changed += 1
            else:
                kept_total += 1
        if changed:
            vocab_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        changed_total += changed
        label = f"4000 book{book}" if series == "4000" else f"book{book}"
        print(f"{label}: updated UK {changed}/{len(data.get('words') or [])}")
    print(f"UK changed {changed_total}, unchanged {kept_total}")
    refresh_notebooks(series)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true", help="refetch Wiktionary pages")
    parser.add_argument("--series", default="2000", choices=["2000", "4000"])
    parser.add_argument(
        "--oxford-uk",
        action="store_true",
        help="rewrite existing phoneticUK to Oxford Learner's notation; leave US unchanged",
    )
    args = parser.parse_args()
    if args.oxford_uk:
        apply_oxford_uk("2000")
        apply_oxford_uk("4000")
        return
    words = vocab_words(args.series)
    titles = wiki_titles_for(words)
    cache = fetch_wiktionary(titles, refresh=args.refresh)
    cache = follow_wiktionary_aliases(cache, words, refresh=False)
    self_check(cache)
    us_path, uk_path, brit_path = ensure_fallback_files()
    us_table = load_us_table(us_path)
    uk_table = load_us_table(uk_path)
    brit = load_britfone(brit_path)
    lexicon = set(us_table) | set(uk_table) | set(brit) | {w.lower() for w in words}
    books = (1, 2, 3, 4, 5, 6) if args.series == "4000" else (1, 2, 3, 4)
    for n in books:
        info = merge_book(n, cache, brit, us_table, uk_table, lexicon, args.series)
        label = f"4000 book{n}" if args.series == "4000" else f"book{n}"
        print(
            f"{label}: {info['withPhonetic']}/{info['count']} with US+UK, "
            f"wikiBoth={info['wikiBoth']} fallbackish={info['fallback']} "
            f"missingUS={len(info['missingUS'])} missingUK={len(info['missingUK'])}"
        )
        if info["missingUS"]:
            print("  US", ", ".join(info["missingUS"][:20]))
        if info["missingUK"]:
            print("  UK", ", ".join(info["missingUK"][:20]))
    refresh_notebooks(args.series)


if __name__ == "__main__":
    main()
