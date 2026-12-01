<#
.SYNOPSIS  Consistent backup of the SQLite database (uses SQLite's online backup API, safe while the app runs).
           Writes database\backups\crm-YYYYMMDD-HHMMSS.db
#>
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'env.ps1')
$db = Join-Path $env:CRM_ROOT 'database\crm.db'
if (-not (Test-Path $db)) { throw "No database found at $db" }
$dir = Join-Path $env:CRM_ROOT 'database\backups'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$target = Join-Path $dir ("crm-{0}.db" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
$py = Join-Path $env:CRM_ROOT 'backend\.venv\Scripts\python.exe'
& $py -c "import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close(); s.close()" $db $target
if ($LASTEXITCODE -ne 0) { throw 'Backup failed' }
Write-Host "Backup written to $target"
