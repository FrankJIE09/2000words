# -*- coding: utf-8 -*-
"""One parallel shard worker for EEW4000 Book 2 new per-word images.

Each shard owns a disjoint list of units and its own audit JSON
(output/_shards/audit_<shard>.json), copied from the main audit at start.
The builder holds a cross-process GPU mutex so several shard workers can run
at the same time without OOM-ing the 12 GB GPU or clobbering each other's
audit. Images are written per word id, so shards never overlap.

Usage:
  python scripts/run_eew4000_book2_shard_worker.py --shard w1 --units 2 3 4 5 6 7 8
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = Path(r"H:\Frank\venvs\eew4000-scenes\Scripts\python.exe")
BUILDER = ROOT / "scripts" / "build_eew4000_book2_new_images.py"
MAIN_AUDIT = ROOT / "output" / "eew4000-book2-new-audit.json"
SHARD_DIR = ROOT / "output" / "_shards"
VOCAB = ROOT / "books" / "eew4000" / "book2" / "assets" / "vocab.json"


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def load_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def kill_tree(pid: int) -> None:
    try:
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=20,
        )
    except Exception:
        pass


def run_builder(args: argparse.Namespace, tag: str, units_with_unaccepted: list[int]) -> tuple[int, bool, float]:
    SHARD_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = SHARD_DIR / f"{args.shard}_{stamp}_{tag}.log"
    cmd = [str(PY), str(BUILDER), "--audit-file", str(args.audit), "--batch", str(args.batch)]
    for u in units_with_unaccepted:
        cmd += ["--unit", str(u)]
    if args.retry_failed:
        cmd.append("--retry-failed")
    log(f"RUN {tag}: {' '.join(cmd[2:])} (timeout={args.unit_timeout}s stall={args.stall_timeout}s)")
    t0 = time.time()
    with log_path.open("wb") as out_h:
        env = os.environ.copy()
        env.setdefault("PYTHONUNBUFFERED", "1")
        env.setdefault("PYTHONIOENCODING", "utf-8")
        proc = subprocess.Popen(
            cmd,
            cwd=str(ROOT),
            stdout=out_h,
            stderr=subprocess.STDOUT,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
        last_size = -1
        last_growth = time.time()
        killed = False
        while True:
            rc = proc.poll()
            elapsed = time.time() - t0
            try:
                size = log_path.stat().st_size
            except OSError:
                size = 0
            if size != last_size:
                last_size = size
                last_growth = time.time()
            if rc is not None:
                break
            if elapsed > args.unit_timeout:
                log(f"KILL {tag}: hard timeout {args.unit_timeout}s -> taskkill pid {proc.pid}")
                kill_tree(proc.pid)
                try:
                    proc.wait(timeout=15)
                except Exception:
                    proc.kill()
                killed = True
                rc = -9
                break
            if elapsed > 90 and time.time() - last_growth > args.stall_timeout:
                log(f"KILL {tag}: no log growth for {args.stall_timeout}s (elapsed {elapsed:.0f}s) -> taskkill pid {proc.pid}")
                kill_tree(proc.pid)
                try:
                    proc.wait(timeout=15)
                except Exception:
                    proc.kill()
                killed = True
                rc = -9
                break
            time.sleep(1.0)
    elapsed = time.time() - t0
    try:
        lines = [ln for ln in log_path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.startswith("[") or "SUMMARY" in ln or "ERROR" in ln or "Traceback" in ln]
        for ln in lines[-4:]:
            log(f"    | {ln[:220]}")
    except Exception:
        pass
    log(f"DONE {tag}: rc={rc} killed={killed} elapsed={elapsed:.1f}s log={log_path.name}")
    return int(rc), killed, elapsed


def status_by_units(vocab: list[dict], audit: dict, units: set[int]) -> dict[int, list[str]]:
    words = audit.get("words", {})
    out: dict[int, list[str]] = {}
    for item in vocab:
        if int(item["unit"]) not in units:
            continue
        ent = words.get(item["id"]) or {}
        if not ent.get("accepted"):
            out.setdefault(int(item["unit"]), []).append(item["word"])
    return out


def exhausted_unit(entries: list[tuple[dict, dict]], max_attempts: int) -> bool:
    """True if every unaccepted word has used all attempts and has QA (needs reset)."""
    if not entries:
        return False
    for _item, ent in entries:
        attempts = ent.get("attempts") or []
        if len(attempts) < max_attempts:
            return False
        if not attempts[-1].get("qa"):
            return False
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", required=True)
    ap.add_argument("--units", type=int, nargs="+", required=True)
    ap.add_argument("--passes", type=int, default=4)
    ap.add_argument("--unit-timeout", type=int, default=900)
    ap.add_argument("--stall-timeout", type=int, default=180)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--max-attempts", type=int, default=4)
    ap.add_argument("--reset", action="store_true", help="overwrite shard audit from main audit")
    args = ap.parse_args()
    args.units = sorted(set(args.units))
    units = set(args.units)
    SHARD_DIR.mkdir(parents=True, exist_ok=True)
    args.audit = SHARD_DIR / f"audit_{args.shard}.json"
    if args.reset or not args.audit.exists():
        shutil.copy2(MAIN_AUDIT, args.audit)
    log(f"SHARD {args.shard} owns units {args.units} audit={args.audit}")

    vocab = load_json(VOCAB, {"words": []})["words"]
    # The shard audit may be old; make sure every vocab word of owned units has an entry.
    audit = load_json(args.audit, {})
    if not isinstance(audit.get("words"), dict):
        log("ERROR invalid shard audit; run with --reset")
        sys.exit(2)

    for p in range(1, args.passes + 1):
        audit = load_json(args.audit, {})
        pending = status_by_units(vocab, audit, units)
        words = audit.get("words", {})
        accepted = sum(1 for item in vocab if int(item["unit"]) in units and (words.get(item["id"]) or {}).get("accepted"))
        total = sum(1 for item in vocab if int(item["unit"]) in units)
        log(f"PASS {p}: shard accepted={accepted}/{total} unaccepted_units={sorted(pending)}")
        if not pending:
            break
        for unit in sorted(pending):
            audit = load_json(args.audit, {})
            words = audit.get("words", {})
            entries = []
            for item in vocab:
                if int(item["unit"]) != unit:
                    continue
                ent = words.get(item["id"]) or {}
                if not ent.get("accepted"):
                    entries.append((item, ent))
            if not entries:
                continue
            args.retry_failed = p >= 2 or exhausted_unit(entries, args.max_attempts)
            before = len(entries)
            rc, killed, elapsed = run_builder(args, f"p{p}_u{unit:02d}", [unit])
            audit = load_json(args.audit, {})
            words = audit.get("words", {})
            remaining = sum(1 for item, _e in entries if not (words.get(item["id"]) or {}).get("accepted"))
            log(f"unit {unit}: rc={rc} killed={killed} elapsed={elapsed:.0f}s newly_accepted={before - remaining}/{before} remaining={remaining}")

    audit = load_json(args.audit, {})
    words = audit.get("words", {})
    pending = status_by_units(vocab, audit, units)
    accepted = sum(1 for item in vocab if int(item["unit"]) in units and (words.get(item["id"]) or {}).get("accepted"))
    total = sum(1 for item in vocab if int(item["unit"]) in units)
    done = not pending
    marker = SHARD_DIR / f"{args.shard}.done.json"
    marker.write_text(
        json.dumps(
            {
                "shard": args.shard,
                "units": args.units,
                "accepted": accepted,
                "total": total,
                "done": done,
                "pending": pending,
                "audit": str(args.audit),
                "updatedAt": datetime.now().isoformat(timespec="seconds"),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    log(f"SHARD END {args.shard}: accepted={accepted}/{total} done={done} pending_units={sorted(pending)}")
    if not done:
        log("PENDING " + json.dumps(pending, ensure_ascii=False))
        sys.exit(3)


if __name__ == "__main__":
    main()
