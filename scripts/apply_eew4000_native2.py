#!/usr/bin/env python3
"""Merge round-2 nativeView (母语画面) outputs into 4000 Essential vocab.json.

Old nativeView is moved to usageNote (so it shows as 用法提示 on the pages).
Output format accepted from data/native_parts/out2/*.json:
  { "id": "画面文字", ... }  or  { "id": { "nativeView": "画面文字" }, ... }
"""
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOCAB_GLOB = os.path.join(ROOT, "books", "eew4000", "book*", "assets", "vocab.json")
OUT_DIR = os.path.join(ROOT, "data", "native_parts", "out2")


def load_views():
    merged = {}
    for path in sorted(glob.glob(os.path.join(OUT_DIR, "*.json"))):
        try:
            data = json.load(open(path, encoding="utf-8"))
        except Exception as e:
            print(f"BAD JSON {os.path.basename(path)}: {e}")
            continue
        if isinstance(data, list):
            data = {str(item.get("id")): item for item in data if isinstance(item, dict)}
        if not isinstance(data, dict):
            print(f"UNEXPECTED {os.path.basename(path)}: {type(data).__name__}")
            continue
        count = 0
        for key, val in data.items():
            if isinstance(val, dict):
                text = str(val.get("nativeView", "")).strip()
            else:
                text = str(val or "").strip()
            if text:
                merged[str(key)] = text
                count += 1
        print(f"loaded {os.path.basename(path)}: {count}")
    return merged


def main():
    apply = "--apply" in sys.argv
    views = load_views()
    all_ids = []
    for path in sorted(glob.glob(VOCAB_GLOB)):
        data = json.load(open(path, encoding="utf-8"))
        all_ids.extend(w["id"] for w in data["words"])
    missing = [i for i in all_ids if i not in views]
    print(f"total={len(all_ids)} views={len(views)} missing={len(missing)}")
    if missing:
        print("missing sample:", missing[:20])
    if not apply:
        print("dry run (pass --apply to write vocab.json)")
        return
    if missing:
        print("refuse to apply with missing ids")
        sys.exit(1)
    for path in sorted(glob.glob(VOCAB_GLOB)):
        data = json.load(open(path, encoding="utf-8"))
        changed = 0
        out_words = []
        for w in data["words"]:
            new_view = views[w["id"]]
            old_view = str(w.get("nativeView") or "").strip()
            existing_note = str(w.get("usageNote") or "").strip()
            if old_view and old_view != new_view and not existing_note:
                w["usageNote"] = old_view
            w["nativeView"] = new_view
            if old_view != new_view:
                changed += 1
            out_words.append(w)
        data["words"] = out_words
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print("updated", os.path.relpath(path, ROOT), "changed", changed)


if __name__ == "__main__":
    main()
