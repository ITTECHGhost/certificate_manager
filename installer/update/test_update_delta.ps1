# =============================================================================
# test_update_delta.ps1 - small (changes-only) server update, under %TEMP% only.
# Never touches C:\AppServ (no service, firewall, pip or MySQL).
# Usage: powershell -ExecutionPolicy Bypass -File installer\update\test_update_delta.ps1 `
#          -OldUpdate dist\release\2.6.1\CertificateManagerUpdate-2.6.1 -NewUpdate dist\release\2.6.2\CertificateManagerUpdate-2.6.2
# The new folder gets this repo's update.ps1 (as the next build will), then:
#   A. a server on <old> with _update_base: the small zip rebuilds and installs <new>
#   B. a server on another version: refused, nothing changed
# =============================================================================
param([Parameter(Mandatory = $true)][string]$OldUpdate, [Parameter(Mandatory = $true)][string]$NewUpdate)
$ErrorActionPreference = "Stop"
$repo = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$py = Join-Path $repo "scripts\server_delta.py"
$root = Join-Path $env:TEMP "cm_delta_test"
if (Test-Path $root) { Remove-Item -Recurse -Force $root }
New-Item -ItemType Directory -Force -Path $root | Out-Null
$fails = @()
$oldVer = (Get-Content (Join-Path $OldUpdate "VERSION.txt") -Raw).Trim()
$newVer = (Get-Content (Join-Path $NewUpdate "VERSION.txt") -Raw).Trim()

function New-Server([string]$Dir, [string]$Version) {
    New-Item -ItemType Directory -Force -Path $Dir | Out-Null
    Set-Content -Encoding ascii -LiteralPath (Join-Path $Dir "server_version.txt") -Value $Version
    '{"host": "localhost", "user": "u", "password": "p", "database": "certificate_manager"}' | Set-Content -Encoding ascii -LiteralPath (Join-Path $Dir "db_config.json")
    robocopy $OldUpdate (Join-Path $Dir "_update_base") /E /XF "update-log-*" "*_from_*" /NFL /NDL /NJH /NJS /NP | Out-Null
}

# New update folder with this repo's update.ps1, and its checksums
$new = Join-Path $root "new\CertificateManagerUpdate-$newVer"
robocopy $NewUpdate $new /E /XF "update-log-*" /NFL /NDL /NJH /NJS /NP | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot "update.ps1") -Destination $new -Force
$prefix = $new.TrimEnd("\") + "\"
Get-ChildItem -LiteralPath $new -Recurse -File | Where-Object { $_.Name -ne "checksums.txt" } | Sort-Object FullName | ForEach-Object {
    "{0}  {1}" -f (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLower(), $_.FullName.Substring($prefix.Length)
} | Set-Content -Encoding utf8 -LiteralPath (Join-Path $new "checksums.txt")
& py -3 $py manifest $OldUpdate $oldVer $root | Out-Null
$small = Join-Path $root "small.zip"
& py -3 $py delta $new $newVer (Join-Path $root "server_manifest_v$oldVer.json") (Join-Path $repo "dist") $small
if ($LASTEXITCODE -ne 0) { "FAIL: delta zip not made"; exit 1 }
$mb = [math]::Round((Get-Item $small).Length / 1MB, 1)
$fullMb = [math]::Round((Get-Item "$NewUpdate.zip" -ErrorAction SilentlyContinue).Length / 1MB, 1)
"small zip: $mb MB (full zip: $fullMb MB)"

$common = @("-Yes", "-SkipPip", "-SkipService", "-SkipFirewall", "-SkipDbCheck")
foreach ($case in "A", "B") {
    $srv = Join-Path $root "server $case"
    New-Server $srv ($(if ($case -eq "A") { $oldVer } else { "1.0.0" }))
    $work = Join-Path $root "work $case"
    Expand-Archive -LiteralPath $small -DestinationPath $work
    $script = Get-ChildItem $work -Filter update.ps1 -Recurse | Select-Object -First 1
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $script.FullName -TargetDir $srv -UpdatesDir (Join-Path $root "updates $case") @common *> (Join-Path $root "log $case.txt")
    $code = $LASTEXITCODE
    $ver = (Get-Content (Join-Path $srv "server_version.txt") -Raw).Trim()
    if ($case -eq "A") {
        if ($code -ne 0) { $fails += "A exit code $code (see $root\log A.txt)" }
        # server_version.txt is written after the database step, which -SkipDbCheck skips
        $srcMain = Join-Path $NewUpdate "server\CertificateManagerServer-$newVer\api\main.py"
        if ((Get-FileHash (Join-Path $srv "main.py")).Hash -ne (Get-FileHash $srcMain).Hash) { $fails += "A main.py is not the $newVer one" }
        if ((Get-Content (Join-Path $srv "_update_base\VERSION.txt") -Raw).Trim() -ne $newVer) { $fails += "A _update_base not replaced" }
        if (-not (Test-Path (Join-Path $srv "_update_base\client\patch_v$newVer.zip"))) { $fails += "A rebuilt client patch not kept" }
        if (-not (Get-ChildItem (Join-Path $root "updates A") -Recurse -Filter "*.zip" -ErrorAction SilentlyContinue)) { $fails += "A client update not published" }
        if (-not (Get-ChildItem (Join-Path $root "updates A") -Recurse -Filter "*_from_*.zip" -ErrorAction SilentlyContinue)) { $fails += "A small client update not published" }
    } else {
        if ($code -eq 0) { $fails += "B wrong base was accepted" }
        if ($ver -ne "1.0.0") { $fails += "B server was changed" }
    }
}
if ($fails.Count -gt 0) { $fails | ForEach-Object { "FAIL: $_" }; exit 1 }
"ALL CHECKS PASSED"
