<#
.SYNOPSIS
  Manage StoreLink CRM accounts: list, add, set-password, set-role, deactivate, activate.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\manage-users.ps1 list
  powershell -ExecutionPolicy Bypass -File scripts\manage-users.ps1 set-password admin@storelink.local
  powershell -ExecutionPolicy Bypass -File scripts\manage-users.ps1 add asha@example.com --name "Asha Rao" --role staff
.NOTES
  Passwords are asked for at a hidden prompt. Works while the app is running.
#>
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'env.ps1')
Set-Location (Join-Path $env:CRM_ROOT 'backend')
& .venv\Scripts\python.exe -m app.manage_users @args
exit $LASTEXITCODE
