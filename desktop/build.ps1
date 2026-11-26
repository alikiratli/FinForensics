# Financial Forensics Dashboard – Desktop-Build
# Aufruf (aus dem Projektordner):  powershell -ExecutionPolicy Bypass -File desktop\build.ps1
#
# 1) PyInstaller -> dist\FinForensics\FinForensics.exe
# 2) Inno Setup  -> dist\installer\FinForensics-Setup-<Version>.exe

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "== 1/2 PyInstaller ==" -ForegroundColor Cyan
& "$root\.venv\Scripts\pyinstaller.exe" "$root\desktop\FinForensics.spec" `
    --noconfirm --distpath "$root\dist" --workpath "$root\build"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller ist fehlgeschlagen." }

Write-Host "== 2/2 Inno Setup ==" -ForegroundColor Cyan
$iscc = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $iscc) {
    Write-Warning "Inno Setup nicht gefunden; nur der Ordner dist\FinForensics wurde erstellt."
    exit 0
}
& $iscc "$root\desktop\installer.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup ist fehlgeschlagen." }

Write-Host "Fertig:" -ForegroundColor Green
Get-ChildItem "$root\dist\installer\*.exe" | ForEach-Object { "  $($_.FullName)  ($([math]::Round($_.Length/1MB)) MB)" }
