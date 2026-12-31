"""Parse official Compass 4000 Essential English word-list PDFs."""
from __future__ import annotations

import json
import re
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
WORDLIST_DIR = ROOT / "4000-essential" / "wordlists"
OUT_DIR = WORDLIST_DIR / "parsed"

WORD = r"(?:etc\.?|[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'\-]*)"
PHRASE = rf"{WORD}(?:\s+{WORD}){{0,2}}"
POS = r"(?:aux(?:\.\s*v)?|adj|adv|prep|conj|pron|det|interj|n|v|b)"
ENTRY_RE = re.compile(rf"^({PHRASE})\s+({POS})\b\.?\s*(.*)$", re.I)
UNIT_RE = re.compile(r"(?i)^unit\s+(\d{1,2})\b")
SKIP_RE = re.compile(
    r"(?i)^(4000 essential|word list|word\s+part|definition|\d+)$"
)
FOOTER_RE = re.compile(r"(?i)\s*4000 Essential English Words.*$")


def pdf_for_book(book: int) -> Path:
    folder = WORDLIST_DIR / f"book{book}"
    pdfs = sorted(folder.glob("*Word List*.pdf")) + sorted(folder.glob("*word list*.pdf"))
    if not pdfs:
        pdfs = sorted(folder.glob("*.pdf"))
    if not pdfs:
        raise SystemExit(f"missing word-list PDF for book {book} in {folder}")
    return pdfs[0]


def clean_def(text: str) -> str:
    text = FOOTER_RE.sub("", text or "")
    return re.sub(r"\s+", " ", text).strip(" .")


def parse_book(book: int) -> dict:
    reader = PdfReader(str(pdf_for_book(book)))
    units: dict[int, list[dict]] = {u: [] for u in range(1, 31)}
    unit = 0
    current: dict | None = None

    def flush() -> None:
        nonlocal current
        if current and unit:
            current["definition"] = clean_def(current["definition"])
            current["pos"] = re.sub(r"\s+", " ", current["pos"].lower()).replace("aux. v", "aux")
            current["word"] = re.sub(r"\s+", " ", current["word"]).strip().lower()
            units[unit].append(current)
        current = None

    for page in reader.pages:
        text = page.extract_text() or ""
        for raw in text.splitlines():
            line = re.sub(r"\s+", " ", raw).strip()
            if not line:
                continue
            m_unit = UNIT_RE.match(line)
            if m_unit:
                flush()
                unit = int(m_unit.group(1))
                continue
            if SKIP_RE.match(line) or unit < 1:
                continue
            m = ENTRY_RE.match(line)
            if m:
                # Wrapped definition lines such as "large number of people" are not headwords.
                flush()
                current = {
                    "word": m.group(1),
                    "pos": m.group(2),
                    "definition": (m.group(3) or "").strip(),
                    "unit": unit,
                }
                continue
            if current:
                current["definition"] = (current["definition"] + " " + line).strip()
    flush()

    words = []
    issues = []
    for u in range(1, 31):
        rows = units[u]
        if len(rows) != 20:
            issues.append(f"U{u}={len(rows)}:{[r['word'] for r in rows]}")
        for i, row in enumerate(rows[:20], 1):
            words.append({**row, "index": i, "part": 1 if i <= 10 else 2})
    return {
        "series": "4000",
        "book": book,
        "count": len(words),
        "issues": issues,
        "words": words,
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for book in range(1, 7):
        data = parse_book(book)
        out = OUT_DIR / f"book{book}.json"
        out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(
            f"book{book}: {data['count']} words, issues={len(data['issues'])} -> {out}",
            flush=True,
        )
        for issue in data["issues"]:
            print(" ", issue, flush=True)


if __name__ == "__main__":
    main()
