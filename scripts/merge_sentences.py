#!/usr/bin/env python3
"""Merge sentence part files into per-book catalogs for the web app.

Input:  sentences/parts/<bookKey>__<start>__<end>.json
        each file is a bare mapping {vocab_id: [{"en": ..., "zh": ...}, ...]}
Output: sentences/<file>.json  with {"series", "book", "sentences": {...}}
        2000-N -> sentences/bookN.json
        4000-N -> sentences/eew4000-bookN.json

Usage:
    python scripts/merge_sentences.py
    python scripts/merge_sentences.py --book 4000-2
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PARTS_DIR = ROOT / "sentences" / "parts"
OUT_DIR = ROOT / "sentences"

PART_RE = re.compile(r"^(?P<stem>(?:eew4000-book\d+|book\d+))__\d+__\d+\.json$")


def book_key_of_stem(stem: str) -> str:
    if stem.startswith("eew4000-book"):
        return "4000-" + stem.rsplit("book", 1)[1]
    return "2000-" + stem.rsplit("book", 1)[1]


def vocab_path(book_key: str) -> Path:
    series, book = book_key.split("-")
    if series == "2000":
        return ROOT / "books" / f"book{book}" / "assets" / "vocab.json"
    return ROOT / "books" / "eew4000" / f"book{book}" / "assets" / "vocab.json"


def out_path(book_key: str) -> Path:
    series, book = book_key.split("-")
    if series == "2000":
        return OUT_DIR / f"book{book}.json"
    return OUT_DIR / f"eew4000-book{book}.json"


def load_vocab_ids(book_key: str) -> list[str]:
    path = vocab_path(book_key)
    if not path.exists():
        raise SystemExit(f"missing vocab: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    words = data.get("words", data if isinstance(data, list) else [])
    return [str(w["id"]) for w in words if isinstance(w, dict) and w.get("id")]


def merge_book(book_key: str, parts: list[Path]) -> dict:
    ids = load_vocab_ids(book_key)
    id_set = set(ids)
    merged: dict[str, list[dict]] = {}
    problems: list[str] = []
    dup_conflicts: list[str] = []

    for part in sorted(parts):
        try:
            data = json.loads(part.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            problems.append(f"{part.name}: unreadable JSON ({exc})")
            continue
        if not isinstance(data, dict):
            problems.append(f"{part.name}: top level is not an object")
            continue
        for key, rows in data.items():
            if key not in id_set:
                problems.append(f"{part.name}: unknown id {key}")
                continue
            if not isinstance(rows, list):
                problems.append(f"{part.name}: {key} is not a list")
                continue
            clean: list[dict] = []
            seen: set[tuple[str, str]] = set()
            for row in rows:
                if not isinstance(row, dict):
                    continue
                en = str(row.get("en") or "").strip()
                zh = str(row.get("zh") or "").strip()
                if not en or not zh or (en, zh) in seen:
                    continue
                seen.add((en, zh))
                clean.append({"en": en, "zh": zh})
            if key in merged:
                if merged[key] != clean:
                    dup_conflicts.append(f"{key} ({part.name})")
                continue
            merged[key] = clean

    for key, rows in merged.items():
        if len(rows) < 3:
            problems.append(f"{key}: only {len(rows)} sentence(s)")

    ordered = {key: merged[key] for key in ids if key in merged}
    series, book = book_key.split("-")
    payload = {
        "series": series,
        "book": int(book),
        "sentences": ordered,
    }
    dest = out_path(book_key)
    dest.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    covered = len(ordered)
    missing = [key for key in ids if key not in ordered]
    total = sum(len(rows) for rows in ordered.values())
    print(f"[{book_key}] {dest.relative_to(ROOT)}: {covered}/{len(ids)} ids, {total} sentences")
    if missing:
        print(f"  missing ids ({len(missing)}): {', '.join(missing[:12])}{' …' if len(missing) > 12 else ''}")
    if dup_conflicts:
        print(f"  conflicting duplicates ({len(dup_conflicts)}): {', '.join(dup_conflicts[:12])}{' …' if len(dup_conflicts) > 12 else ''}")
    if problems:
        print(f"  problems ({len(problems)}):")
        for line in problems[:30]:
            print(f"    - {line}")
    return {"bookKey": book_key, "covered": covered, "expected": len(ids), "total": total, "problems": problems}


def main() -> None:
    ap = argparse.ArgumentParser(description="Merge sentence parts into per-book catalogs.")
    ap.add_argument("--book", help="book key such as 4000-2 or 2000-3 (default: all found in parts/)")
    args = ap.parse_args()

    if not PARTS_DIR.exists():
        raise SystemExit(f"no parts directory: {PARTS_DIR}")

    groups: dict[str, list[Path]] = {}
    for part in sorted(PARTS_DIR.glob("*.json")):
        m = PART_RE.match(part.name)
        if not m:
            continue
        groups.setdefault(book_key_of_stem(m.group("stem")), []).append(part)

    keys = sorted(groups)
    if args.book:
        if args.book not in groups:
            raise SystemExit(f"no parts found for book {args.book}")
        keys = [args.book]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for key in keys:
        merge_book(key, groups[key])


if __name__ == "__main__":
    main()
