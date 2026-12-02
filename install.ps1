# pymol-zh-pack installer  (managed block is idempotent)
# Usage:  powershell -ExecutionPolicy Bypass -File .\install.ps1
$ErrorActionPreference = "Stop"

$src      = $PSScriptRoot
$homeDir  = $env:USERPROFILE
$targetDir = Join-Path $homeDir ".pymol\zh_pack"
$rcPath    = Join-Path $homeDir ".pymolrc.py"

$begin = "# >>> pymol-zh-pack >>>"
$end   = "# <<< pymol-zh-pack <<<"

Write-Host "[1/4] checking source files ..." -ForegroundColor Cyan
foreach ($f in @("pymol_zh.py", "zh_pack.json")) {
    $p = Join-Path $src $f
    if (-not (Test-Path $p)) { throw "missing file: $p" }
}

Write-Host "[2/4] copying to $targetDir" -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
Copy-Item (Join-Path $src "pymol_zh.py")  $targetDir -Force
Copy-Item (Join-Path $src "zh_pack.json") $targetDir -Force

Write-Host "[3/4] patching $rcPath" -ForegroundColor Cyan
$old = ""
if (Test-Path $rcPath) {
    $old = [System.IO.File]::ReadAllText($rcPath, [System.Text.Encoding]::UTF8)
}
# strip a previous managed block, if any
$pattern = [regex]::Escape($begin) + ".*?" + [regex]::Escape($end)
$stripped = [regex]::Replace($old, $pattern, "", "Singleline").TrimEnd()

$block = @"
$begin
# managed by pymol-zh-pack installer -- do not edit inside this block
import sys as _sys
_zh_home = r"$targetDir"
if _zh_home not in _sys.path:
    _sys.path.insert(0, _zh_home)
try:
    import pymol_zh as _pymol_zh
    _pymol_zh.init()
except Exception as _zh_err:
    print("[pymol-zh] load failed:", _zh_err)
$end
"@

$new = if ([string]::IsNullOrWhiteSpace($stripped)) { $block } else { "$stripped`r`n`r`n$block" }

if (Test-Path $rcPath) {
    $current = [System.IO.File]::ReadAllText($rcPath, [System.Text.Encoding]::UTF8)
    if ($current -ne $new) {
        $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
        $backup = "$rcPath.bak-$stamp"
        $n = 1
        while (Test-Path $backup) {
            $backup = "$rcPath.bak-$stamp-$n"
            $n++
        }
        Copy-Item $rcPath $backup -Force
        Write-Host "      backup -> $backup"
    } else {
        Write-Host "      already up to date, no backup needed"
    }
}

$utf8 = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($rcPath, $new, $utf8)

Write-Host "[4/4] done" -ForegroundColor Green
Write-Host ""
Write-Host "  installed to : $targetDir"
Write-Host "  startup file : $rcPath"
Write-Host ""
Write-Host "  next: launch PyMOL. The console should print a banner from pymol-zh-pack." -ForegroundColor Yellow
Write-Host "        Inside PyMOL type:  zhhelp" -ForegroundColor Yellow
Write-Host "        To disable temporarily:  zhtoggle" -ForegroundColor Yellow
