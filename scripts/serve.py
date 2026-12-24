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
NOTEBOOK_LOCK = threading.Lock()
BOOK_IDS = {1, 2, 3, 4}


def notebook_path(book_id: int) -> Path:
    return NOTEBOOK_DIR / f"book{book_id}.json"


def empty_notebook(book_id: int) -> dict:
    return {
        "book": book_id,
        "type": "passages",
        "updatedAt": None,
        "count": 0,
        "sentences": [],
    }


def read_notebook(book_id: int) -> dict:
    path = notebook_path(book_id)
    if not path.exists():
        return empty_notebook(book_id)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return empty_notebook(book_id)
    if isinstance(data, list):
        data = {"book": book_id, "type": "passages", "sentences": data}
    sentences = data.get("sentences") or data.get("passages") or data.get("words") or []
    data["book"] = book_id
    data["type"] = "passages"
    data["sentences"] = sentences
    data["count"] = len(sentences)
    return data


def write_notebook(book_id: int, payload: dict) -> dict:
    NOTEBOOK_DIR.mkdir(parents=True, exist_ok=True)
    sentences = payload.get("sentences") or payload.get("passages") or payload.get("words") or []
    if not isinstance(sentences, list):
        raise ValueError("sentences must be a list")
    data = {
        "book": book_id,
        "type": "passages",
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "count": len(sentences),
        "sentences": sentences,
    }
    path = notebook_path(book_id)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return data


class RangeHandler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _book_id(self) -> int | None:
        qs = parse_qs(urlparse(self.path).query)
        raw = (qs.get("book") or ["1"])[0]
        try:
            book_id = int(raw)
        except ValueError:
            return None
        return book_id if book_id in BOOK_IDS else None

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
            book_id = self._book_id()
            if not book_id:
                self._send_json(400, {"error": "book must be 1-4"})
                return
            with NOTEBOOK_LOCK:
                self._send_json(200, read_notebook(book_id))
            return
        super().do_GET()

    def do_PUT(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/api/notebook":
            self.send_error(404, "Not found")
            return
        book_id = self._book_id()
        if not book_id:
            self._send_json(400, {"error": "book must be 1-4"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
            if not isinstance(payload, dict):
                raise ValueError("payload must be an object")
            with NOTEBOOK_LOCK:
                saved = write_notebook(book_id, payload)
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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--root", type=Path, default=ROOT)
    args = ap.parse_args()
    os.chdir(args.root)
    mimetypes.add_type("audio/mpeg", ".mp3")
    handler = partial(RangeHandler, directory=str(args.root))
    with socketserver.ThreadingTCPServer(("127.0.0.1", args.port), handler) as httpd:
        httpd.allow_reuse_address = True
        print(f"Serving {args.root} at http://127.0.0.1:{args.port}/web/", flush=True)
        print("Range requests enabled (MP3 seek OK)", flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    main()
