<#
.SYNOPSIS  Runs every quality gate: backend lint + tests (with coverage), frontend type-check + lint + unit tests,
           and optionally the Playwright end-to-end suite.
.EXAMPLE   powershell -ExecutionPolicy Bypass -File scripts\test.ps1 -E2E
#>
param([switch]$E2E)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'env.ps1')
$failed = @()
function Run([string]$name, [scriptblock]$block) {
  Write-Host "`n==> $name" -ForegroundColor Cyan
  & $block
  if ($LASTEXITCODE -ne 0) { $script:failed += $name; Write-Host "FAILED: $name" -ForegroundColor Red }
}

Push-Location (Join-Path $env:CRM_ROOT 'backend')
Run 'Backend lint (ruff)' { & .venv\Scripts\ruff.exe check app tests }
Run 'Backend tests (pytest + coverage)' { & .venv\Scripts\python.exe -m pytest -o addopts="" -q --cov=app --cov-report=term --cov-report=xml }
Pop-Location

Push-Location (Join-Path $env:CRM_ROOT 'frontend')
Run 'Frontend type-check (tsc)' { npx tsc -b --pretty }
Run 'Frontend lint (eslint)' { npx eslint . }
Run 'Frontend unit tests (vitest)' { npx vitest run }
if ($E2E) { Run 'End-to-end tests (Playwright)' { npx playwright test } }
Pop-Location

if ($failed.Count) { Write-Host "`nFailed: $($failed -join ', ')" -ForegroundColor Red; exit 1 }
Write-Host "`nAll checks passed." -ForegroundColor Green
