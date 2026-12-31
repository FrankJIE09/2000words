#!/usr/bin/env python3
"""Merge data/native_parts/out/*.json into 4000 Essential vocab.json files."""
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOCAB_GLOB = os.path.join(ROOT, "books", "eew4000", "book*", "assets", "vocab.json")
IN_DIR = os.path.join(ROOT, "data", "native_parts", "in")
OUT_DIR = os.path.join(ROOT, "data", "native_parts", "out")


def load_entries():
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
            if not isinstance(val, dict):
                continue
            senses = val.get("zhSenses", [])
            if isinstance(senses, str):
                senses = [senses] if senses.strip() else []
            if not isinstance(senses, list):
                senses = []
            merged[str(key)] = {
                "zhFull": str(val.get("zhFull", "")).strip(),
                "zhSenses": [str(s).strip() for s in senses if str(s).strip()],
                "nativeView": str(val.get("nativeView", "")).strip(),
            }
            count += 1
        print(f"loaded {os.path.basename(path)}: {count}")
    return merged


def main():
    apply = "--apply" in sys.argv
    entries = load_entries()
    all_ids = []
    for path in sorted(glob.glob(VOCAB_GLOB)):
        data = json.load(open(path, encoding="utf-8"))
        all_ids.extend(w["id"] for w in data["words"])
    missing = [i for i in all_ids if i not in entries]
    empty_full = [i for i in all_ids if i in entries and not entries[i]["zhFull"]]
    empty_native = [i for i in all_ids if i in entries and not entries[i]["nativeView"]]
    print(f"total={len(all_ids)} merged={len(entries)} missing={len(missing)} emptyFull={len(empty_full)} emptyNative={len(empty_native)}")
    if missing:
        print("missing sample:", missing[:20])
    if empty_full:
        print("emptyFull sample:", empty_full[:20])
    if empty_native:
        print("emptyNative sample:", empty_native[:20])
    if not apply:
        print("dry run (pass --apply to write vocab.json)")
        return
    if missing:
        print("refuse to apply with missing ids")
        sys.exit(1)
    for path in sorted(glob.glob(VOCAB_GLOB)):
        data = json.load(open(path, encoding="utf-8"))
        out_words = []
        for w in data["words"]:
            entry = entries[w["id"]]
            rebuilt = {}
            for k, v in w.items():
                if k in ("zhFull", "zhSenses", "nativeView"):
                    continue
                rebuilt[k] = v
                if k == "zh":
                    rebuilt["zhFull"] = entry["zhFull"]
                    rebuilt["zhSenses"] = entry["zhSenses"]
                    rebuilt["nativeView"] = entry["nativeView"]
            if "zhFull" not in rebuilt:
                rebuilt["zhFull"] = entry["zhFull"]
                rebuilt["zhSenses"] = entry["zhSenses"]
                rebuilt["nativeView"] = entry["nativeView"]
            out_words.append(rebuilt)
        data["words"] = out_words
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print("updated", os.path.relpath(path, ROOT), len(out_words))


if __name__ == "__main__":
    main()
