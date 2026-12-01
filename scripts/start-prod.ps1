<#
.SYNOPSIS  Production-style single-port run: builds the frontend and serves it from FastAPI.
           Browse to http://127.0.0.1:8000 (API docs at /api/docs).
#>
param([int]$Port = 8000, [string]$BindHost = '127.0.0.1')
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'env.ps1')
Push-Location (Join-Path $env:CRM_ROOT 'frontend')
npm run build
if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed' }
Pop-Location
Set-Location (Join-Path $env:CRM_ROOT 'backend')
& .venv\Scripts\python.exe -m alembic upgrade head
$env:SERVE_FRONTEND = 'true'
& .venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host $BindHost --port $Port --workers 1
