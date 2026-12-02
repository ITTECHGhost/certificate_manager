# =============================================================================
# update.ps1 - started by Update.bat on the SERVER laptop. Never run on a client.
#   1. checksums.txt: every file of this folder is intact
#   2. version: newer than the installed server (server_version.txt)
#   3. server\setup_server.ps1: code + database (it backs up and rolls back itself)
#   4. client\patch_vX.Y.Z.zip: published, so every client offers the update
# A log is written next to this file: update-log-<time>.txt
# Test parameters: -TargetDir -UpdatesDir -Yes -Force -SkipPip -SkipService -SkipFirewall -SkipDbCheck
# =============================================================================
param(
    [string]$TargetDir = "C:\AppServ\www\certificate_manager_api",
    [string]$UpdatesDir = "",
    [switch]$Yes,
    [switch]$Force,
    [switch]$SkipPip,
    [switch]$SkipService,
    [switch]$SkipFirewall,
    [switch]$SkipDbCheck
)
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot

function Ok([string]$m) { Write-Host "[OK] $m" -ForegroundColor Green }
function Fail([string]$m) { Write-Host "[ERROR] $m" -ForegroundColor Red; try { Stop-Transcript | Out-Null } catch {}; exit 1 }

function Compare-Version([string]$a, [string]$b) {
    $pa = @($a.Split(".") | ForEach-Object { [int]$_ }) + @(0, 0, 0)
    $pb = @($b.Split(".") | ForEach-Object { [int]$_ }) + @(0, 0, 0)
    for ($i = 0; $i -lt 3; $i++) { if ($pa[$i] -ne $pb[$i]) { return [math]::Sign($pa[$i] - $pb[$i]) } }
    return 0
}

$log = Join-Path $here ("update-log-{0:yyyyMMdd-HHmmss}.txt" -f (Get-Date))
try { Start-Transcript -Path $log | Out-Null } catch { $log = $null }

$version = (Get-Content (Join-Path $here "VERSION.txt") -Raw).Trim()
Write-Host "=== Certificate Manager update $version ==="

# 1. Files intact
$sums = Join-Path $here "checksums.txt"
if (-not (Test-Path $sums)) { Fail "checksums.txt is missing: this is not a complete update folder." }
$bad = @()
foreach ($line in Get-Content $sums) {
    if ($line -notmatch '^([0-9a-f]{64})  (.+)$') { continue }
    $path = Join-Path $here $Matches[2]
    if (-not (Test-Path -LiteralPath $path)) { $bad += "missing: $($Matches[2])"; continue }
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLower() -ne $Matches[1]) { $bad += "changed: $($Matches[2])" }
}
if ($bad.Count) { $bad | Select-Object -First 10 | ForEach-Object { Write-Host "  $_" }; Fail "$($bad.Count) file(s) damaged or missing. Copy the update folder again." }
Ok "All files intact"

# 1b. Changes-only update (delta.json): rebuild the full update folder from the copy of the
# last applied update (<TargetDir>\_update_base), check it, then run its update.ps1.
$deltaFile = Join-Path $here "delta.json"
if (Test-Path $deltaFile) {
    $delta = Get-Content $deltaFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $baseDir = Join-Path $TargetDir "_update_base"
    $full = "CertificateManagerUpdate-$version.zip"
    $installedFile = Join-Path $TargetDir "server_version.txt"
    $installed = if (Test-Path $installedFile) { (Get-Content $installedFile -Raw).Trim() } else { "" }
    if ($installed -ne $delta.base) { Fail "This small update is only for a server on $($delta.base) (this server: '$installed'). Use the full update $full instead. Nothing was changed." }
    $baseVerFile = Join-Path $baseDir "VERSION.txt"
    $baseVer = if (Test-Path $baseVerFile) { (Get-Content $baseVerFile -Raw).Trim() } else { "" }
    if ($baseVer -ne $delta.base) { Fail "The copy of update $($delta.base) is not on this server ($baseDir). Use the full update $full once. Nothing was changed." }
    Write-Host "Small update $($delta.base) -> $version : rebuilding the full update folder..."
    $stage = $here.TrimEnd("\") + "_full"
    if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
    $oldClient = "patch_v$($delta.base).zip"
    robocopy $baseDir $stage /E /XF $oldClient /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { Fail "Copying $baseDir failed (robocopy code $LASTEXITCODE)." }
    $oldSrv = Join-Path $stage "server\CertificateManagerServer-$($delta.base)"
    if (Test-Path $oldSrv) { Rename-Item -LiteralPath $oldSrv -NewName "CertificateManagerServer-$version" }
    foreach ($p in $delta.deleted) {
        $t = Join-Path $stage ($p.Replace("{v}", $version).Replace("/", "\"))
        if (Test-Path -LiteralPath $t) { Remove-Item -LiteralPath $t -Force }
    }
    $prefix = $here.TrimEnd("\") + "\"
    $skip = @("checksums.txt", "delta.json", "full_checksums.txt", "client_manifest.json")
    Get-ChildItem -LiteralPath $here -Recurse -File | ForEach-Object {
        $rel = $_.FullName.Substring($prefix.Length)
        if ($skip -contains $rel -or $rel -like "update-log-*") { return }
        $dest = Join-Path $stage $rel
        New-Item -ItemType Directory -Force -Path (Split-Path $dest -Parent) | Out-Null
        Copy-Item -LiteralPath $_.FullName -Destination $dest -Force
    }
    # (client\patch_v<v>_from_<old>.zip is copied too: clients on <old> download only that)
    # Client full patch = old full patch + changes zip - deleted files, checked against its manifest
    if ($delta.client) {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $cdir = Join-Path $stage "_client_build"
        [IO.Compression.ZipFile]::ExtractToDirectory((Join-Path $baseDir "client\$oldClient"), $cdir)
        $fromZip = [IO.Compression.ZipFile]::OpenRead((Join-Path $here "client\$($delta.client.from_zip)"))
        try {
            foreach ($e in $fromZip.Entries) {
                if (-not $e.Name) { continue }
                $dest = Join-Path $cdir $e.FullName.Replace("/", "\")
                New-Item -ItemType Directory -Force -Path (Split-Path $dest -Parent) | Out-Null
                [IO.Compression.ZipFileExtensions]::ExtractToFile($e, $dest, $true)
            }
        } finally { $fromZip.Dispose() }
        foreach ($p in $delta.client.deleted) {
            $t = Join-Path $cdir $p.Replace("/", "\")
            if (Test-Path -LiteralPath $t) { Remove-Item -LiteralPath $t -Force }
        }
        $cman = (Get-Content (Join-Path $here "client_manifest.json") -Raw -Encoding UTF8 | ConvertFrom-Json).files
        $want = @{}; foreach ($pr in $cman.PSObject.Properties) { $want[$pr.Name] = $pr.Value }
        $cprefix = $cdir.TrimEnd("\") + "\"
        $have = @(Get-ChildItem -LiteralPath $cdir -Recurse -File)
        $cbad = @()
        foreach ($f in $have) {
            $rel = $f.FullName.Substring($cprefix.Length).Replace("\", "/")
            if (-not $want.ContainsKey($rel)) { $cbad += "extra: $rel"; continue }
            if ((Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLower() -ne $want[$rel]) { $cbad += "changed: $rel" }
        }
        if ($have.Count -ne $want.Count) { $cbad += "client files: $($have.Count) of $($want.Count)" }
        if ($cbad.Count) { $cbad | Select-Object -First 10 | ForEach-Object { Write-Host "  $_" }; Fail "The rebuilt client update does not match. Use the full update $full. Nothing was changed." }
        $newClient = Join-Path $stage "client\patch_v$version.zip"
        $zip = [IO.Compression.ZipFile]::Open($newClient, [IO.Compression.ZipArchiveMode]::Create)
        try {
            foreach ($f in $have) {
                $rel = $f.FullName.Substring($cprefix.Length).Replace("\", "/")
                [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $f.FullName, $rel, [IO.Compression.CompressionLevel]::Optimal) | Out-Null
            }
        } finally { $zip.Dispose() }
        Remove-Item -Recurse -Force $cdir
    }
    # The rebuilt folder must match the release exactly
    $sprefix = $stage.TrimEnd("\") + "\"
    $expected = @{}
    foreach ($line in Get-Content (Join-Path $here "full_checksums.txt")) { if ($line -match '^([0-9a-f]{64})  (.+)$') { $expected[$Matches[2]] = $Matches[1] } }
    $bad = @()
    $lines = @()
    foreach ($f in (Get-ChildItem -LiteralPath $stage -Recurse -File | Where-Object { $_.Name -ne "checksums.txt" } | Sort-Object FullName)) {
        $rel = $f.FullName.Substring($sprefix.Length)
        $h = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLower()
        if ($rel -ne "client\patch_v$version.zip" -and $rel -notlike "client\*_from_*") {
            if (-not $expected.ContainsKey($rel)) { $bad += "extra: $rel" } elseif ($expected[$rel] -ne $h) { $bad += "changed: $rel" }
            $expected.Remove($rel)
        }
        $lines += "{0}  {1}" -f $h, $rel
    }
    foreach ($k in $expected.Keys) { $bad += "missing: $k" }
    if ($bad.Count) { $bad | Select-Object -First 10 | ForEach-Object { Write-Host "  $_" }; Fail "$($bad.Count) file(s) differ after rebuilding. Use the full update $full. Nothing was changed." }
    Set-Content -Encoding utf8 -LiteralPath (Join-Path $stage "checksums.txt") -Value $lines
    Ok "Full update folder rebuilt and checked: $stage"
    $fwd = @{ TargetDir = $TargetDir }
    if ($UpdatesDir) { $fwd["UpdatesDir"] = $UpdatesDir }
    foreach ($s in "Yes", "Force", "SkipPip", "SkipService", "SkipFirewall", "SkipDbCheck") { if ((Get-Variable $s).Value) { $fwd[$s] = $true } }
    try { Stop-Transcript | Out-Null } catch {}
    & (Join-Path $stage "update.ps1") @fwd
    exit $LASTEXITCODE
}

# 2. Version
$installedFile = Join-Path $TargetDir "server_version.txt"
$installed = if (Test-Path $installedFile) { (Get-Content $installedFile -Raw).Trim() } else { "" }
if ($installed) {
    $cmp = Compare-Version $version $installed
    if ($cmp -le 0 -and -not $Force) { Fail "The server already has version $installed (this update is $version). Nothing was changed." }
    Ok "Installed server: $installed -> $version"
} else {
    Write-Host "Installed server version is unknown (installed before 2.3.0)."
}
if (-not $Yes) {
    $answer = Read-Host "Update the server to $version now? The API stops for about a minute. (y/n)"
    if ($answer -notmatch '^(y|yes)$') { Fail "Cancelled. Nothing was changed." }
}

# 3. Server code + database
$setup = Get-ChildItem (Join-Path $here "server") -Filter setup_server.ps1 -Recurse | Select-Object -First 1
if (-not $setup) { Fail "server\...\setup_server.ps1 not found in the update folder." }
$args2 = @{ TargetDir = $TargetDir }
foreach ($s in "SkipPip", "SkipService", "SkipFirewall", "SkipDbCheck") { if ((Get-Variable $s).Value) { $args2[$s] = $true } }
& $setup.FullName @args2
if ($LASTEXITCODE -ne 0) { Fail "The server update stopped (see the lines above). The client update was NOT published." }
Ok "Server updated to $version"

# 4. Client patch
$patch = Get-ChildItem (Join-Path $here "client") -Filter "patch_v*.zip" -ErrorAction SilentlyContinue | Where-Object { $_.Name -notlike "*_from_*" } | Select-Object -First 1
if (-not $patch) {
    Write-Host "[SKIP] No client patch in this update."
} else {
    $notesFile = Join-Path $here "client\CHANGES.txt"
    $notes = if (Test-Path $notesFile) { (Get-Content $notesFile -Raw -Encoding UTF8).Trim() } else { "" }
    $publish = Join-Path $TargetDir "publish_client_update.ps1"
    $pubArgs = @{ Zip = $patch.FullName; Notes = $notes }
    if ($UpdatesDir) { $pubArgs["BaseDir"] = $UpdatesDir }
    & $publish @pubArgs
    if ($LASTEXITCODE -ne 0) { Fail "The server is updated, but publishing the client update failed. Run publish_client_update.bat with $($patch.FullName)." }
    Ok "Client update $($patch.BaseName) published: clients offer it at their next start"
}

# 5. Keep this update folder: the base of the next small (changes-only) update
$keepBase = Join-Path $TargetDir "_update_base"
if (Test-Path $keepBase) { Remove-Item -Recurse -Force $keepBase }
robocopy $here $keepBase /E /XF "update-log-*" "*_from_*" /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { Write-Host "[WARNING] Could not keep a copy in $keepBase (robocopy code $LASTEXITCODE): the next update must be the full zip." -ForegroundColor Yellow }
else { Ok "Copy kept for the next small update: $keepBase" }

Write-Host ""
Write-Host "[SUCCESS] Update $version finished." -ForegroundColor Green
if ($log) { Write-Host "Log: $log" }
try { Stop-Transcript | Out-Null } catch {}
exit 0
