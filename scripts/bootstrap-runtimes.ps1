<#
.SYNOPSIS
  Downloads portable Node.js and Python into .tools\ from official sources and verifies their checksums.
.DESCRIPTION
  - Node.js: official Windows x64 zip from nodejs.org, checked against the published SHASUMS256.txt.
  - Python: the official CPython NuGet package ("python", published by the Python Software Foundation),
    checked against the SHA-512 hash in the nuget.org catalog. python.org documents this package for
    machines without a system-wide Python install.
  There is no installer, no registry change and no PATH change. Delete .tools\ to remove everything.
  Usage:  powershell -ExecutionPolicy Bypass -File scripts\bootstrap-runtimes.ps1
#>
[CmdletBinding()]
param(
  [string]$NodeVersion = '26.14.0',
  [string]$PythonVersion = '3.14.10',
  [switch]$Force
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.IO.Compression.FileSystem

$root = Split-Path -Parent $PSScriptRoot
$tools = Join-Path $root '.tools'
$downloads = Join-Path $tools 'downloads'
New-Item -ItemType Directory -Force -Path $downloads | Out-Null

function Save-Url([string]$Url, [string]$Dest) {
  if ($Force -or -not (Test-Path $Dest)) {
    Write-Host "  downloading $Url"
    Invoke-WebRequest -Uri $Url -OutFile $Dest -UseBasicParsing
  }
}

function Expand-Clean([string]$Archive, [string]$Staging) {
  if (Test-Path $Staging) { Remove-Item -Recurse -Force $Staging }
  [System.IO.Compression.ZipFile]::ExtractToDirectory($Archive, $Staging)
}

# ---------------- Node.js ----------------
$nodeDir = Join-Path $tools 'node'
if (-not $Force -and (Test-Path (Join-Path $nodeDir 'node.exe'))) {
  Write-Host "Node.js already present in .tools\node"
} else {
  Write-Host "Node.js v$NodeVersion"
  $zipName = "node-v$NodeVersion-win-x64.zip"
  $zip = Join-Path $downloads $zipName
  Save-Url "https://nodejs.org/dist/v$NodeVersion/$zipName" $zip
  $sums = [string](Invoke-WebRequest -Uri "https://nodejs.org/dist/v$NodeVersion/SHASUMS256.txt" -UseBasicParsing).Content
  $line = ($sums -split "`n") | Where-Object { $_.Trim().EndsWith("  $zipName") } | Select-Object -First 1
  if (-not $line) { throw "No checksum for $zipName in SHASUMS256.txt" }
  $expected = ($line.Trim() -split '\s+')[0].ToLower()
  $actual = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
  if ($actual -ne $expected) { Remove-Item $zip -Force; throw "Node.js checksum mismatch (expected $expected, got $actual)" }
  Write-Host "  SHA-256 verified: $actual"
  $staging = Join-Path $tools '_node_staging'
  Expand-Clean $zip $staging
  if (Test-Path $nodeDir) { Remove-Item -Recurse -Force $nodeDir }
  Move-Item (Join-Path $staging "node-v$NodeVersion-win-x64") $nodeDir
  Remove-Item -Recurse -Force $staging
}

# ---------------- Python ----------------
$pyDir = Join-Path $tools 'python'
if (-not $Force -and (Test-Path (Join-Path $pyDir 'python.exe'))) {
  Write-Host "Python already present in .tools\python"
} else {
  Write-Host "Python $PythonVersion (official NuGet package)"
  $reg = Invoke-RestMethod -Uri "https://api.nuget.org/v3/registration5-semver1/python/$PythonVersion.json" -UseBasicParsing
  $catalog = Invoke-RestMethod -Uri $reg.catalogEntry -UseBasicParsing
  if ($catalog.packageHashAlgorithm -ne 'SHA512') { throw "Unexpected hash algorithm: $($catalog.packageHashAlgorithm)" }
  if ($catalog.authors -notmatch 'Python Software Foundation') { throw "Unexpected package author: $($catalog.authors)" }
  $expected = ([BitConverter]::ToString([Convert]::FromBase64String($catalog.packageHash))).Replace('-', '').ToLower()
  $pkg = Join-Path $downloads "python.$PythonVersion.nupkg"
  Save-Url $reg.packageContent $pkg
  $actual = (Get-FileHash $pkg -Algorithm SHA512).Hash.ToLower()
  if ($actual -ne $expected) { Remove-Item $pkg -Force; throw "Python package checksum mismatch" }
  Write-Host "  SHA-512 verified"
  $staging = Join-Path $tools '_py_staging'
  Expand-Clean $pkg $staging
  if (Test-Path $pyDir) { Remove-Item -Recurse -Force $pyDir }
  Move-Item (Join-Path $staging 'tools') $pyDir
  Remove-Item -Recurse -Force $staging
}

# ---------------- Sanity checks ----------------
$py = Join-Path $pyDir 'python.exe'
& (Join-Path $nodeDir 'node.exe') --version
& $py --version
& $py -m pip --version 2>$null
if ($LASTEXITCODE -ne 0) {
  Write-Host "pip not bundled; bootstrapping it with ensurepip"
  & $py -m ensurepip --default-pip
}
& $py -c "import venv, sqlite3; print('venv OK, sqlite', sqlite3.sqlite_version)"
Write-Host "Runtimes ready in .tools\"
