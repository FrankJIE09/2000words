"""Static file server with HTTP Range support (required for MP3 seeking)."""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import socketserver
import threading
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")
NOTEBOOK_DIR = ROOT / "notebooks"
STARS_DIR = ROOT / "stars"
HINTS_DIR = ROOT / "hints"
STUDY_DIR = ROOT / "study"
NOTEBOOK_LOCK = threading.Lock()
STARS_LOCK = threading.Lock()
HINTS_LOCK = threading.Lock()
STUDY_LOCK = threading.Lock()
BOOK_IDS = {1, 2, 3, 4}
BOOK_IDS_4000 = {1, 2, 3, 4, 5, 6}
HINT_MAX = 4000
STUDY_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
STUDY_MAX_WORDS = 3000
STUDY_MAX_SESSIONS = 300


def parse_series_book(handler_path: str) -> tuple[str, int] | None:
    qs = parse_qs(urlparse(handler_path).query)
    series_raw = (qs.get("series") or ["2000"])[0].strip().lower()
    series = "4000" if series_raw in {"4000", "eew4000"} else "2000"
    raw = (qs.get("book") or ["1"])[0]
    try:
        book_id = int(raw)
    except ValueError:
        return None
    allowed = BOOK_IDS_4000 if series == "4000" else BOOK_IDS
    if book_id not in allowed:
        return None
    return series, book_id


def notebook_path(book_id: int, series: str = "2000") -> Path:
    if series == "4000":
        return NOTEBOOK_DIR / f"eew4000-book{book_id}.json"
    return NOTEBOOK_DIR / f"book{book_id}.json"


def empty_notebook(book_id: int, series: str = "2000") -> dict:
    payload = {
        "book": book_id,
        "type": "words",
        "updatedAt": None,
        "count": 0,
        "words": [],
    }
    if series == "4000":
        payload["series"] = "4000"
    return payload


def vocab_rows(payload: dict) -> list:
    rows = payload.get("words") or []
    if not isinstance(rows, list):
        return []
    cleaned = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        word = str(item.get("word") or "").strip()
        audio = item.get("audio") or {}
        start = item.get("start", audio.get("start"))
        end = item.get("end", audio.get("end"))
        if not word or start is None or end is None:
            continue
        cleaned.append(item)
    return cleaned


def read_notebook(book_id: int, series: str = "2000") -> dict:
    path = notebook_path(book_id, series)
    if not path.exists():
        return empty_notebook(book_id, series)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return empty_notebook(book_id, series)
    if isinstance(data, list):
        data = {"book": book_id, "words": data}
    words = vocab_rows(data if isinstance(data, dict) else {})
    data = {
        "book": book_id,
        "type": "words",
        "updatedAt": data.get("updatedAt") if isinstance(data, dict) else None,
        "count": len(words),
        "words": words,
    }
    if series == "4000":
        data["series"] = "4000"
    return data


def stars_path(book_id: int, series: str = "2000") -> Path:
    if series == "4000":
        return STARS_DIR / f"eew4000-book{book_id}.json"
    return STARS_DIR / f"book{book_id}.json"


def empty_stars(book_id: int, series: str = "2000") -> dict:
    payload = {
        "book": book_id,
        "updatedAt": None,
        "stars": {},
    }
    if series == "4000":
        payload["series"] = "4000"
    return payload


def clamp_star(value) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return 0
    if n >= 2:
        return 2
    if n >= 1:
        return 1
    return 0


def clean_stars(payload) -> dict:
    raw = {}
    if isinstance(payload, dict):
        raw = payload.get("stars") if isinstance(payload.get("stars"), dict) else payload
    cleaned = {}
    if not isinstance(raw, dict):
        return cleaned
    for key, value in raw.items():
        word_id = str(key or "").strip()
        n = clamp_star(value)
        if word_id and n:
            cleaned[word_id] = n
    return cleaned


def read_stars(book_id: int, series: str = "2000") -> dict:
    path = stars_path(book_id, series)
    if not path.exists():
        return empty_stars(book_id, series)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return empty_stars(book_id, series)
    stars = clean_stars(data if isinstance(data, dict) else {})
    out = {
        "book": book_id,
        "updatedAt": data.get("updatedAt") if isinstance(data, dict) else None,
        "stars": stars,
    }
    if series == "4000":
        out["series"] = "4000"
    return out


def write_stars(book_id: int, payload: dict, series: str = "2000") -> dict:
    STARS_DIR.mkdir(parents=True, exist_ok=True)
    data = {
        "book": book_id,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "stars": clean_stars(payload),
    }
    if series == "4000":
        data["series"] = "4000"
    path = stars_path(book_id, series)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return data


def hints_path(book_id: int, series: str = "2000") -> Path:
    if series == "4000":
        return HINTS_DIR / f"eew4000-book{book_id}.json"
    return HINTS_DIR / f"book{book_id}.json"


def empty_hints(book_id: int, series: str = "2000") -> dict:
    payload = {
        "book": book_id,
        "updatedAt": None,
        "hints": {},
    }
    if series == "4000":
        payload["series"] = "4000"
    return payload


def clean_hints(payload) -> dict:
    raw = {}
    if isinstance(payload, dict):
        raw = payload.get("hints") if isinstance(payload.get("hints"), dict) else payload
    cleaned = {}
    if not isinstance(raw, dict):
        return cleaned
    for key, value in raw.items():
        word_id = str(key or "").strip()
        text = str(value or "").replace("\r\n", "\n").strip()
        if word_id and text:
            cleaned[word_id] = text[:HINT_MAX]
    return cleaned


def read_hints(book_id: int, series: str = "2000") -> dict:
    path = hints_path(book_id, series)
    if not path.exists():
        return empty_hints(book_id, series)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return empty_hints(book_id, series)
    hints = clean_hints(data if isinstance(data, dict) else {})
    out = {
        "book": book_id,
        "updatedAt": data.get("updatedAt") if isinstance(data, dict) else None,
        "hints": hints,
    }
    if series == "4000":
        out["series"] = "4000"
    return out


def write_hints(book_id: int, payload: dict, series: str = "2000") -> dict:
    HINTS_DIR.mkdir(parents=True, exist_ok=True)
    data = {
        "book": book_id,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "hints": clean_hints(payload),
    }
    if series == "4000":
        data["series"] = "4000"
    path = hints_path(book_id, series)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return data


def write_notebook(book_id: int, payload: dict, series: str = "2000") -> dict:
    NOTEBOOK_DIR.mkdir(parents=True, exist_ok=True)
    words = vocab_rows(payload)
    data = {
        "book": book_id,
        "type": "words",
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "count": len(words),
        "words": words,
    }
    if series == "4000":
        data["series"] = "4000"
    path = notebook_path(book_id, series)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return data


def study_path(date: str) -> Path:
    return STUDY_DIR / f"{date}.json"


def empty_study_day(date: str) -> dict:
    return {"date": date, "updatedAt": None, "sessions": []}


def _study_num(value, hi: float = 1e9) -> float:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return 0.0
    if n != n or n < 0:
        return 0.0
    return min(n, hi)


def _study_ms(value) -> int:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return 0
    if n != n or n < 0:
        return 0
    return int(min(n, 1e14))


def clean_study_session(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    sid = str(raw.get("id") or "").strip()[:120]
    if not sid:
        return None
    pages = {}
    raw_pages = raw.get("pages") if isinstance(raw.get("pages"), dict) else {}
    for key, val in list(raw_pages.items())[:30]:
        name = str(key or "").strip()[:40]
        if not name or not isinstance(val, dict):
            continue
        pages[name] = {
            "sec": round(_study_num(val.get("sec"), 86400 * 7), 1),
            "series": str(val.get("series") or "")[:12],
            "book": int(_study_num(val.get("book", val.get("bookId")), 99)),
            "unit": int(_study_num(val.get("unit"), 999)),
            "word": str(val.get("word") or "")[:120],
        }
    locations = {}
    raw_locs = raw.get("locations") if isinstance(raw.get("locations"), dict) else {}
    for key, val in list(raw_locs.items())[:30]:
        name = str(key or "").strip()[:40]
        if not name or not isinstance(val, dict):
            continue
        locations[name] = {
            "page": name,
            "at": _study_ms(val.get("at")),
            "series": str(val.get("series") or "")[:12],
            "book": int(_study_num(val.get("book"), 99)),
            "unit": int(_study_num(val.get("unit"), 999)),
            "word": str(val.get("word") or "")[:120],
            "id": str(val.get("id") or "")[:80],
            "index": int(_study_num(val.get("index"), 99999)),
            "total": int(_study_num(val.get("total"), 99999)),
        }
    words = {}
    raw_words = raw.get("words") if isinstance(raw.get("words"), dict) else {}
    for key, val in list(raw_words.items())[:STUDY_MAX_WORDS]:
        if not isinstance(val, dict):
            continue
        wkey = str(key or "").strip()[:160]
        word = str(val.get("word") or "").strip()[:80]
        if not wkey or not word:
            continue
        words[wkey] = {
            "id": str(val.get("id") or "")[:80],
            "word": word,
            "series": str(val.get("series") or "2000")[:12],
            "book": int(_study_num(val.get("book"), 99)),
            "unit": int(_study_num(val.get("unit"), 999)),
            "page": str(val.get("page") or "")[:20],
            "at": _study_ms(val.get("at")),
        }
    return {
        "id": sid,
        "date": str(raw.get("date") or "")[:10],
        "startedAt": _study_ms(raw.get("startedAt")),
        "updatedAt": _study_ms(raw.get("updatedAt")),
        "lastActiveAt": _study_ms(raw.get("lastActiveAt")),
        "durationSec": round(_study_num(raw.get("durationSec"), 86400), 1),
        "pages": pages,
        "locations": locations,
        "words": words,
    }


def read_study_day(date: str) -> dict:
    path = study_path(date)
    if not path.exists():
        return empty_study_day(date)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return empty_study_day(date)
    if not isinstance(data, dict):
        return empty_study_day(date)
    sessions = []
    raw_sessions = data.get("sessions") if isinstance(data.get("sessions"), list) else []
    for raw in raw_sessions:
        cleaned = clean_study_session(raw)
        if cleaned:
            cleaned["date"] = date
            sessions.append(cleaned)
    return {
        "date": date,
        "updatedAt": data.get("updatedAt"),
        "sessions": sessions,
    }


def write_study_day(date: str, payload: dict) -> dict:
    STUDY_DIR.mkdir(parents=True, exist_ok=True)
    sessions = sorted(
        payload.get("sessions") or [],
        key=lambda s: (s.get("startedAt") or 0, s.get("id") or ""),
    )[-STUDY_MAX_SESSIONS:]
    data = {
        "date": date,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "sessions": sessions,
    }
    path = study_path(date)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return data


def upsert_study_session(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("payload must be an object")
    session = clean_study_session(payload.get("session"))
    if not session:
        raise ValueError("session.id is required")
    date = str(payload.get("date") or session.get("date") or "").strip()
    if not STUDY_DATE_RE.match(date):
        raise ValueError("date must be YYYY-MM-DD")
    session["date"] = date
    day = read_study_day(date)
    sessions = day["sessions"]
    replaced = False
    for i, existing in enumerate(sessions):
        if existing.get("id") == session["id"]:
            # Ignore stale snapshots (e.g. a late beacon from an old page).
            if (session.get("updatedAt") or 0) >= (existing.get("updatedAt") or 0):
                sessions[i] = session
            else:
                session = existing
            replaced = True
            break
    if not replaced:
        sessions.append(session)
    day = write_study_day(date, {"sessions": sessions})
    return {"date": date, "session": session, "updatedAt": day["updatedAt"]}


def list_study_days(limit: int = 31) -> list:
    days = []
    if not STUDY_DIR.is_dir():
        return days
    paths = sorted(
        (p for p in STUDY_DIR.glob("*.json") if STUDY_DATE_RE.match(p.stem)),
        key=lambda p: p.stem,
        reverse=True,
    )
    for path in paths[:limit]:
        day = read_study_day(path.stem)
        if day["sessions"] or path.exists():
            days.append(day)
    return days


class RangeHandler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _book_id(self) -> tuple[str, int] | None:
        return parse_series_book(self.path)

    def _send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/notebook":
            parsed_book = self._book_id()
            if not parsed_book:
                self._send_json(400, {"error": "book must be 1-4, or series=4000 book 1-6"})
                return
            series, book_id = parsed_book
            with NOTEBOOK_LOCK:
                self._send_json(200, read_notebook(book_id, series))
            return
        if parsed.path == "/api/stars":
            parsed_book = self._book_id()
            if not parsed_book:
                self._send_json(400, {"error": "book must be 1-4, or series=4000 book 1-6"})
                return
            series, book_id = parsed_book
            with STARS_LOCK:
                self._send_json(200, read_stars(book_id, series))
            return
        if parsed.path == "/api/hints":
            parsed_book = self._book_id()
            if not parsed_book:
                self._send_json(400, {"error": "book must be 1-4, or series=4000 book 1-6"})
                return
            series, book_id = parsed_book
            with HINTS_LOCK:
                self._send_json(200, read_hints(book_id, series))
            return
        if parsed.path == "/api/study":
            qs = parse_qs(parsed.query)
            raw_date = (qs.get("date") or [""])[0].strip()
            if raw_date:
                if not STUDY_DATE_RE.match(raw_date):
                    self._send_json(400, {"error": "date must be YYYY-MM-DD"})
                    return
                with STUDY_LOCK:
                    self._send_json(200, read_study_day(raw_date))
                return
            try:
                limit = int((qs.get("limit") or ["31"])[0])
            except ValueError:
                limit = 31
            limit = max(1, min(limit, 120))
            with STUDY_LOCK:
                self._send_json(200, {"days": list_study_days(limit), "today": datetime.now().strftime("%Y-%m-%d")})
            return
        super().do_GET()

    def do_PUT(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path not in {"/api/notebook", "/api/stars", "/api/hints", "/api/study"}:
            self.send_error(404, "Not found")
            return
        if parsed.path == "/api/study":
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8") or "{}")
                if not isinstance(payload, dict):
                    raise ValueError("payload must be an object")
                with STUDY_LOCK:
                    saved = upsert_study_session(payload)
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})
                return
            self._send_json(200, saved)
            return
        parsed_book = self._book_id()
        if not parsed_book:
            self._send_json(400, {"error": "book must be 1-4, or series=4000 book 1-6"})
            return
        series, book_id = parsed_book
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
            if not isinstance(payload, dict):
                raise ValueError("payload must be an object")
            if parsed.path == "/api/stars":
                with STARS_LOCK:
                    saved = write_stars(book_id, payload, series)
            elif parsed.path == "/api/hints":
                with HINTS_LOCK:
                    saved = write_hints(book_id, payload, series)
            else:
                with NOTEBOOK_LOCK:
                    saved = write_notebook(book_id, payload, series)
        except Exception as exc:
            self._send_json(400, {"error": str(exc)})
            return
        self._send_json(200, saved)

    def do_POST(self) -> None:
        self.do_PUT()

    def end_headers(self) -> None:
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def send_head(self):
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            return super().send_head()
        if not os.path.isfile(path):
            self.send_error(404, "File not found")
            return None

        ctype = self.guess_type(path)
        try:
            f = open(path, "rb")
        except OSError:
            self.send_error(404, "File not found")
            return None

        fs = os.fstat(f.fileno())
        size = fs.st_size
        range_header = self.headers.get("Range")

        if not range_header:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(size))
            self.send_header("Last-Modified", self.date_time_string(fs.st_mtime))
            self.end_headers()
            return f

        m = RANGE_RE.match(range_header.strip())
        if not m:
            f.close()
            self.send_error(400, "Invalid Range")
            return None

        start_s, end_s = m.groups()
        start = int(start_s) if start_s else 0
        end = int(end_s) if end_s else size - 1
        if end >= size:
            end = size - 1
        if start > end or start >= size:
            f.close()
            self.send_error(416, "Requested Range Not Satisfiable")
            return None

        length = end - start + 1
        self.send_response(206)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Last-Modified", self.date_time_string(fs.st_mtime))
        self.end_headers()
        f.seek(start)
        self._range_length = length  # type: ignore[attr-defined]
        return f

    def copyfile(self, source, outputfile) -> None:
        length = getattr(self, "_range_length", None)
        if length is None:
            super().copyfile(source, outputfile)
            return
        remaining = length
        bufsize = 64 * 1024
        while remaining > 0:
            chunk = source.read(min(bufsize, remaining))
            if not chunk:
                break
            outputfile.write(chunk)
            remaining -= len(chunk)
        self._range_length = None  # type: ignore[attr-defined]


class StudyServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    # Browser keep-alive handlers must not keep the process alive after the window closes.
    daemon_threads = True
    block_on_close = False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--root", type=Path, default=ROOT)
    args = ap.parse_args()
    os.chdir(args.root)
    mimetypes.add_type("audio/mpeg", ".mp3")
    handler = partial(RangeHandler, directory=str(args.root))
    with StudyServer(("127.0.0.1", args.port), handler) as httpd:
        print(f"Serving {args.root} at http://127.0.0.1:{args.port}/web/", flush=True)
        print("Range requests enabled (MP3 seek OK)", flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    main()
