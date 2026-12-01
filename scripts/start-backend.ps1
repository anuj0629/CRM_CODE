<#
.SYNOPSIS  Starts the FastAPI backend on http://127.0.0.1:8000 with auto-reload (development).
#>
param([int]$Port = 8000)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'env.ps1')
Set-Location (Join-Path $env:CRM_ROOT 'backend')
& .venv\Scripts\python.exe -m alembic upgrade head
& .venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --reload --reload-dir app --host 127.0.0.1 --port $Port
