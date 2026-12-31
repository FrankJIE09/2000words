"""Resolve 2000 Core vs 4000 Essential book directories."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def normalize_series(series: str | None) -> str:
    raw = str(series or "2000").strip().lower()
    if raw in {"4000", "eew4000", "essential"}:
        return "4000"
    return "2000"


def book_dir(series: str | None, book: int) -> Path:
    series = normalize_series(series)
    if series == "4000":
        return ROOT / "books" / "eew4000" / f"book{book}"
    return ROOT / "books" / f"book{book}"


def assets_dir(series: str | None, book: int) -> Path:
    return book_dir(series, book) / "assets"


def notebook_path(series: str | None, book: int) -> Path:
    series = normalize_series(series)
    name = f"eew4000-book{book}.json" if series == "4000" else f"book{book}.json"
    return ROOT / "notebooks" / name


def stars_path(series: str | None, book: int) -> Path:
    series = normalize_series(series)
    name = f"eew4000-book{book}.json" if series == "4000" else f"book{book}.json"
    return ROOT / "stars" / name


def hints_path(series: str | None, book: int) -> Path:
    series = normalize_series(series)
    name = f"eew4000-book{book}.json" if series == "4000" else f"book{book}.json"
    return ROOT / "hints" / name


def allowed_books(series: str | None) -> range:
    return range(1, 7) if normalize_series(series) == "4000" else range(1, 5)
