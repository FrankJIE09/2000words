# -*- coding: utf-8 -*-
"""Supervisor for EEW4000 Book 2 new per-word images.

Runs build_eew4000_book2_new_images.py unit by unit in short-lived processes,
with a hard timeout and a stall watchdog. A hung process (or its whole process
tree) is killed and the supervisor moves on; the builder is resumable through
output/eew4000-book2-new-audit.json, so no accepted work is lost.

Usage:
  python scripts/supervise_eew4000_book2_new_images.py
  python scripts/supervise_eew4000_book2_new_images.py --unit-timeout 420 --stall-timeout 120
  python scripts/supervise_eew4000_book2_new_images.py --start-unit 2 --max-passes 3
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = Path(r"H:\Frank\venvs\eew4000-scenes\Scripts\python.exe")
BUILDER = ROOT / "scripts" / "build_eew4000_book2_new_images.py"
AUDIT = ROOT / "output" / "eew4000-book2-new-audit.json"
VOCAB = ROOT / "books" / "eew4000" / "book2" / "assets" / "vocab.json"
LOG_DIR = ROOT / "output" / "_supervisor"
SUP_LOG = ROOT / "output" / "eew4000-book2-new-supervisor.log"


def log(msg: str) -> None:
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    SUP_LOG.parent.mkdir(parents=True, exist_ok=True)
    with SUP_LOG.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def load_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def unaccepted_by_unit() -> dict[int, list[str]]:
    vocab = load_json(VOCAB, {"words": []})["words"]
    audit = load_json(AUDIT, {"words": {}})
    words = audit.get("words", {})
    out: dict[int, list[str]] = {}
    for item in vocab:
        ent = words.get(item["id"]) or {}
        if not ent.get("accepted"):
            out.setdefault(int(item["unit"]), []).append(item["word"])
    return out


def counts() -> tuple[int, int]:
    vocab = load_json(VOCAB, {"words": []})["words"]
    audit = load_json(AUDIT, {"words": {}})
    words = audit.get("words", {})
    accepted = sum(1 for item in vocab if (words.get(item["id"]) or {}).get("accepted"))
    return accepted, len(vocab)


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


def run_builder(tag: str, builder_args: list[str], timeout: int, stall: int) -> tuple[int, bool, float]:
    """Run one builder invocation with hard timeout + stall watchdog.

    Returns (exit_code, killed, elapsed_seconds).
    """
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = LOG_DIR / f"{stamp}_{tag}.log"
    cmd = [str(PY), str(BUILDER)] + builder_args
    log(f"RUN {tag}: {' '.join(builder_args)} (timeout={timeout}s stall={stall}s) -> {log_path.name}")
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
            if elapsed > timeout:
                log(f"KILL {tag}: hard timeout {timeout}s -> taskkill pid {proc.pid}")
                kill_tree(proc.pid)
                try:
                    proc.wait(timeout=15)
                except Exception:
                    proc.kill()
                killed = True
                rc = -9
                break
            # Allow generous warmup before stall watchdog activates.
            if elapsed > 60 and time.time() - last_growth > stall:
                log(f"KILL {tag}: no log growth for {stall}s (elapsed {elapsed:.0f}s) -> taskkill pid {proc.pid}")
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
    tail_lines = []
    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")
        for ln in text.splitlines():
            if ln.startswith("[") or "SUMMARY" in ln or "UNACCEPTED" in ln or "ERROR" in ln or "Traceback" in ln:
                tail_lines.append(ln)
    except Exception:
        pass
    tail = tail_lines[-3:] if tail_lines else []
    log(f"DONE {tag}: rc={rc} killed={killed} elapsed={elapsed:.1f}s")
    for ln in tail:
        log(f"    | {ln[:220]}")
    return int(rc), killed, elapsed


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit-timeout", type=int, default=420, help="hard timeout per unit invocation (seconds)")
    ap.add_argument("--stall-timeout", type=int, default=120, help="kill if log has no new output for this long (seconds)")
    ap.add_argument("--max-passes", type=int, default=3, help="max full passes (pass 1 normal, later passes reset failed words)")
    ap.add_argument("--start-unit", type=int, default=1)
    ap.add_argument("--only-units", type=int, nargs="+", default=None)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--verify-timeout", type=int, default=180)
    ap.add_argument("--no-final", action="store_true", help="do not run --write-catalog --verify at the end")
    args = ap.parse_args()

    log("=" * 70)
    log(f"SUPERVISOR start (unit_timeout={args.unit_timeout}s stall={args.stall_timeout}s max_passes={args.max_passes})")
    try:
        import torch  # noqa: F401
    except Exception:
        pass
    for p in range(1, args.max_passes + 1):
        pending = unaccepted_by_unit()
        acc, total = counts()
        log(f"PASS {p}: accepted={acc}/{total} units_with_unaccepted={sorted(pending)}")
        if not pending:
            break
        units = sorted(u for u in pending if u >= args.start_unit)
        if args.only_units:
            units = [u for u in units if u in set(args.only_units)]
        if not units:
            log("no units to process in this pass")
            break
        made_progress_pass = False
        for unit in units:
            before_acc, _ = counts()
            b_args = ["--unit", str(unit), "--batch", str(args.batch)]
            if p >= 2:
                b_args.append("--retry-failed")
            rc, killed, elapsed = run_builder(f"p{p}_u{unit:02d}", b_args, args.unit_timeout, args.stall_timeout)
            after_acc, _ = counts()
            if after_acc > before_acc:
                made_progress_pass = True
            log(f"unit {unit}: rc={rc} killed={killed} elapsed={elapsed:.0f}s accepted {before_acc} -> {after_acc}")
        pending_after = unaccepted_by_unit()
        acc2, total = counts()
        log(f"PASS {p} end: accepted={acc2}/{total} still_unaccepted_words={sum(len(v) for v in pending_after.values())}")
        if not pending_after:
            break
        if not made_progress_pass and p >= args.max_passes:
            log("no progress in pass; stopping")

    acc, total = counts()
    pending = unaccepted_by_unit()
    if not pending and not args.no_final:
        rc, killed, elapsed = run_builder(
            "final_catalog_verify", ["--write-catalog", "--verify"], args.verify_timeout or 180, 90
        )
        log(f"final catalog+verify rc={rc}")
    else:
        log(f"STOP with {sum(len(v) for v in pending.values())} unaccepted word(s): "
            + ", ".join(f"u{u}:{v}" for u, v in sorted(pending.items())))
    log(f"SUPERVISOR end accepted={acc}/{total}")


if __name__ == "__main__":
    main()
