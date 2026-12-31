"""Generate one Chinese TTS clip per vocab gloss.

Uses the local Windows Huihui voice so generation stays reliable offline.
Existing clips are kept unless --force is set.

Usage:
  python scripts/build_zh_audio.py
  python scripts/build_zh_audio.py 2
  python scripts/build_zh_audio.py --force
"""
from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIN_BYTES = 800
FFMPEG_CANDIDATES = [
    Path(
        r"C:\Users\Frank\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-full_build\bin\ffmpeg.exe"
    ),
    Path("ffmpeg"),
]


def find_ffmpeg() -> str:
    for cand in FFMPEG_CANDIDATES:
        if cand.name == "ffmpeg" or cand.exists():
            return str(cand)
    raise SystemExit("ffmpeg not found")


def jobs_for_book(book: int, series: str = "2000") -> list[dict]:
    if series == "4000":
        assets = ROOT / "books" / "eew4000" / f"book{book}" / "assets"
    else:
        assets = ROOT / "books" / f"book{book}" / "assets"
    data = json.loads((assets / "vocab.json").read_text(encoding="utf-8"))
    out_dir = assets / "zh"
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = []
    for item in data.get("words") or []:
        zh = (item.get("zh") or "").strip()
        word_id = item.get("id") or ""
        if not zh or not word_id:
            continue
        dest = out_dir / f"{word_id}.mp3"
        jobs.append({"id": word_id, "zh": zh, "mp3": dest})
    return jobs


def needs_build(dest: Path, force: bool) -> bool:
    return force or (not dest.exists()) or dest.stat().st_size < MIN_BYTES


def synth_wavs(jobs: list[dict], wav_dir: Path) -> None:
    manifest = wav_dir / "jobs.json"
    rows = []
    for job in jobs:
        wav = wav_dir / f"{job['id']}.wav"
        rows.append({"text": job["zh"], "wav": str(wav)})
        job["wav"] = wav
    manifest.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    ps = f"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voice = $synth.GetInstalledVoices() | Where-Object {{ $_.VoiceInfo.Culture.Name -like 'zh*' }} | Select-Object -First 1
if (-not $voice) {{ throw 'no Chinese SAPI voice' }}
$synth.SelectVoice($voice.VoiceInfo.Name)
$jobs = Get-Content -Raw -Encoding UTF8 '{manifest.as_posix()}' | ConvertFrom-Json
$i = 0
foreach ($job in $jobs) {{
  $synth.SetOutputToWaveFile($job.wav)
  $synth.Speak([string]$job.text)
  $i++
  if ($i % 40 -eq 0) {{ Write-Output ("synth " + $i + "/" + $jobs.Count) }}
}}
$synth.SetOutputToNull()
$synth.Dispose()
Write-Output ("synth done " + $i)
"""
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if proc.returncode != 0:
        raise SystemExit(proc.stderr[-2000:] or proc.stdout[-2000:] or "SAPI synth failed")
    print(proc.stdout.strip(), flush=True)


def wav_to_mp3(ffmpeg: str, wav: Path, mp3: Path) -> None:
    tmp = mp3.with_name(mp3.stem + ".tmp.mp3")
    proc = subprocess.run(
        [ffmpeg, "-y", "-i", str(wav), "-c:a", "libmp3lame", "-q:a", "4", str(tmp)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        if tmp.exists():
            tmp.unlink()
        raise RuntimeError((proc.stderr or proc.stdout or "ffmpeg failed")[-400:])
    tmp.replace(mp3)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("book", nargs="?", type=int)
    ap.add_argument("--series", default="2000", choices=["2000", "4000"])
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    if args.series == "4000":
        allowed = {1, 2, 3, 4, 5, 6}
        books = [args.book] if args.book else [1, 2, 3, 4, 5, 6]
    else:
        allowed = {1, 2, 3, 4}
        books = [args.book] if args.book else [1, 2, 3, 4]
    if args.book and args.book not in allowed:
        raise SystemExit(f"book {args.book} is not valid for series {args.series}")
    jobs = []
    skipped = 0
    for book in books:
        for job in jobs_for_book(book, args.series):
            if needs_build(job["mp3"], args.force):
                jobs.append(job)
            else:
                skipped += 1
    print(f"tts jobs={len(jobs)} skip={skipped}", flush=True)
    if not jobs:
        print("done ok=0 skip=%d fail=0" % skipped, flush=True)
        return
    ffmpeg = find_ffmpeg()
    ok = 0
    fail = 0
    with tempfile.TemporaryDirectory() as tmp:
        wav_dir = Path(tmp)
        synth_wavs(jobs, wav_dir)
        for i, job in enumerate(jobs, 1):
            wav = job["wav"]
            try:
                if (not wav.exists()) or wav.stat().st_size < 1000:
                    raise RuntimeError("missing wav")
                wav_to_mp3(ffmpeg, wav, job["mp3"])
                if job["mp3"].stat().st_size < MIN_BYTES:
                    raise RuntimeError("short mp3")
                ok += 1
            except Exception as exc:
                fail += 1
                print(f"FAIL {job['id']}: {job['zh']} ({exc})", flush=True)
            if i % 40 == 0:
                print(f"encode {i}/{len(jobs)}", flush=True)
    print(f"done ok={ok} skip={skipped} fail={fail}", flush=True)
    raise SystemExit(1 if fail else 0)


if __name__ == "__main__":
    main()
