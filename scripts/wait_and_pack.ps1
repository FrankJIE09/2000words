$ErrorActionPreference = "Continue"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $root

function BookReady($n) {
  $srt = Join-Path $root "books\book$n\assets\book.srt"
  $seg = Join-Path $root "books\book$n\assets\transcript_segments.json"
  $mp3 = Join-Path $root "books\book$n\assets\book.seekable.mp3"
  return (Test-Path $srt) -and (Test-Path $seg) -and (Test-Path $mp3) -and ((Get-Item $srt).Length -gt 1000)
}

Write-Host "Waiting for ASR books 2-4... $(Get-Date -Format o)"
while ($true) {
  $ok1 = BookReady 1
  $ok2 = BookReady 2
  $ok3 = BookReady 3
  $ok4 = BookReady 4
  Write-Host ("[{0}] book1={1} book2={2} book3={3} book4={4}" -f (Get-Date -Format "HH:mm:ss"), $ok1, $ok2, $ok3, $ok4)

  $log = Join-Path $root "books\asr_all.log"
  if ((Test-Path $log) -and (Select-String -Path $log -Pattern "ALL ASR DONE" -Quiet)) {
    if ($ok1 -and $ok2 -and $ok3 -and $ok4) { break }
  }
  if ($ok1 -and $ok2 -and $ok3 -and $ok4) { break }

  if ((Test-Path $log) -and (Select-String -Path $log -Pattern "ASR book .* FAILED" -Quiet)) {
    Write-Host "ASR reported FAILED"
    exit 1
  }
  Start-Sleep -Seconds 120
}

Write-Host "All books ready — packing..."
python scripts\pack_mac.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "PACK COMPLETE $(Get-Date -Format o)"
Get-Item (Join-Path $root "pack\2000words-mac.zip") | Format-List FullName, Length
