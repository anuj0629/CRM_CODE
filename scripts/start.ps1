<#
.SYNOPSIS  Development mode: opens the backend in a second window and runs the frontend in this one.
           Then browse to http://localhost:5173. Close both windows (or Ctrl+C) to stop.
#>
$ErrorActionPreference = 'Stop'
$backend = Join-Path $PSScriptRoot 'start-backend.ps1'
Start-Process powershell -ArgumentList @('-NoExit', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$backend`"") | Out-Null
Write-Host "Backend starting in a separate window (http://127.0.0.1:8000/api/docs)..."
Start-Sleep -Seconds 3
& (Join-Path $PSScriptRoot 'start-frontend.ps1')
