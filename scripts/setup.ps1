<#
.SYNOPSIS
  One-command setup for StoreLink CRM on Windows. Safe to re-run: every step is idempotent.
.DESCRIPTION
  1. Portable Node.js + Python in .tools\ (official downloads, checksum-verified). Skips if already present.
  2. .env from .env.example, with a random SECRET_KEY and random seed-user passwords.
  3. Backend virtual environment + pinned Python packages.
  4. Frontend packages from package-lock.json (npm ci).
  5. Playwright Chromium for end-to-end tests (inside .tools\, optional).
  6. Database migrations, seed users/tags, and the initial WooCommerce import (demo store by default).
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -SkipBrowsers -NoImport
#>
param(
  [switch]$SkipBrowsers,
  [switch]$NoImport,
  [switch]$UseSystemRuntimes   # skip the portable download and use Node.js/Python already on PATH
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Step([string]$text) { Write-Host "`n==> $text" -ForegroundColor Cyan }
function New-Secret([int]$bytes = 32) {
  $buffer = New-Object byte[] $bytes
  $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  $rng.GetBytes($buffer); $rng.Dispose()
  return ([Convert]::ToBase64String($buffer) -replace '[+/=]', '')
}
function Invoke-Checked([scriptblock]$block, [string]$what) {
  & $block
  if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)" }
}

Step "1/6 Runtimes (portable, inside .tools\)"
if ($UseSystemRuntimes) {
  Write-Host "  using system Node.js / Python (-UseSystemRuntimes)"
} else {
  & (Join-Path $PSScriptRoot 'bootstrap-runtimes.ps1')
}
. (Join-Path $PSScriptRoot 'env.ps1')
foreach ($tool in 'node', 'python') {
  if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "$tool not found. Run without -UseSystemRuntimes or install it." }
}

Step "2/6 Environment file"
$envFile = Join-Path $root '.env'
$credentials = $null
if (-not (Test-Path $envFile)) {
  $content = Get-Content (Join-Path $root '.env.example') -Raw
  $adminPw = New-Secret 12
  $staffPw = New-Secret 12
  $content = $content -replace '(?m)^SECRET_KEY=.*$', "SECRET_KEY=$(New-Secret 48)"
  $content = $content -replace '(?m)^SEED_ADMIN_PASSWORD=.*$', "SEED_ADMIN_PASSWORD=$adminPw"
  $content = $content -replace '(?m)^SEED_STAFF_PASSWORD=.*$', "SEED_STAFF_PASSWORD=$staffPw"
  [IO.File]::WriteAllText($envFile, $content, (New-Object Text.UTF8Encoding $false))  # UTF-8 without BOM
  $credentials = @{ admin = $adminPw; staff = $staffPw }
  Write-Host "  created .env with generated secrets"
} else {
  Write-Host "  .env already exists (left unchanged)"
}

Step "3/6 Backend packages"
$py = Join-Path $root 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { Invoke-Checked { python -m venv (Join-Path $root 'backend\.venv') } 'Creating the virtual environment' }
Invoke-Checked { & $py -m pip install --disable-pip-version-check -q -r (Join-Path $root 'backend\requirements-dev.txt') } 'pip install'
Write-Host "  backend packages installed"

Step "4/6 Frontend packages"
Push-Location (Join-Path $root 'frontend')
Invoke-Checked { npm ci --no-audit --loglevel=error } 'npm ci'
Pop-Location

Step "5/6 Playwright browser (for end-to-end tests)"
if ($SkipBrowsers) { Write-Host "  skipped (-SkipBrowsers)" } else {
  Push-Location (Join-Path $root 'frontend')
  Invoke-Checked { npx playwright install chromium } 'Playwright browser install'
  Pop-Location
}

Step "6/6 Database"
Push-Location (Join-Path $root 'backend')
Invoke-Checked { & $py -m alembic upgrade head } 'Database migration'
$seedArgs = @('-m', 'app.seed')
if (-not $NoImport) { $seedArgs += '--import' }
Invoke-Checked { & $py @seedArgs } 'Seeding'
Pop-Location

Write-Host "`nSetup complete." -ForegroundColor Green
Write-Host "Start the app:   start.cmd   (or scripts\start-backend.ps1 + scripts\start-frontend.ps1)"
Write-Host "Then open:       http://localhost:5173"
if ($credentials) {
  Write-Host "`nSign-in accounts (also stored in your local .env):" -ForegroundColor Yellow
  Write-Host "  admin@storelink.local  /  $($credentials.admin)"
  Write-Host "  staff@storelink.local  /  $($credentials.staff)"
} else {
  Write-Host "`nSign in with the SEED_ADMIN_EMAIL / SEED_ADMIN_PASSWORD values in your .env."
}
