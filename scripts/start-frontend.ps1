<#
.SYNOPSIS  Starts the Vite dev server on http://localhost:5173 (proxies /api to the backend on port 8000).
#>
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'env.ps1')
Set-Location (Join-Path $env:CRM_ROOT 'frontend')
npm run dev
