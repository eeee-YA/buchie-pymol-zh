# pymol-zh-pack uninstaller
# Usage:  powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
$ErrorActionPreference = "Stop"

$homeDir   = $env:USERPROFILE
$targetDir = Join-Path $homeDir ".pymol\zh_pack"
$rcPath    = Join-Path $homeDir ".pymolrc.py"

$begin = "# >>> pymol-zh-pack >>>"
$end   = "# <<< pymol-zh-pack <<<"

if (Test-Path $rcPath) {
    $txt = [System.IO.File]::ReadAllText($rcPath, [System.Text.Encoding]::UTF8)
    if ($txt.Contains($begin)) {
        $pattern = [regex]::Escape($begin) + ".*?" + [regex]::Escape($end)
        $txt = [regex]::Replace($txt, $pattern, "", "Singleline").TrimEnd()
        $utf8 = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($rcPath, $txt, $utf8)
        Write-Host "removed startup block from $rcPath" -ForegroundColor Green
    } else {
        Write-Host "no managed block found in $rcPath"
    }
} else {
    Write-Host "no $rcPath, nothing to do"
}

if (Test-Path $targetDir) {
    Remove-Item $targetDir -Recurse -Force
    Write-Host "removed $targetDir" -ForegroundColor Green
}

Write-Host "uninstalled. PyMOL is back to stock English." -ForegroundColor Yellow
