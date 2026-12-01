<#
.SYNOPSIS
  Project-local environment for StoreLink CRM. Dot-source it before running any tool:
      . .\scripts\env.ps1
.DESCRIPTION
  Uses the portable runtimes in .tools\ if they exist, and falls back to system installs otherwise.
  Points every cache and temp folder that npm, pip, Playwright, Node and Python write to at a
  location inside the project, so nothing is written outside the project folder.
  All paths are computed from this script's location, so the folder can be moved or copied to
  another PC or drive letter.
  Changes apply to the current PowerShell session only. Nothing global is modified.
#>
$script:CrmRoot = Split-Path -Parent $PSScriptRoot
$env:CRM_ROOT = $script:CrmRoot

$tools = Join-Path $script:CrmRoot '.tools'
$nodeDir = Join-Path $tools 'node'
$pyDir = Join-Path $tools 'python'

$prepend = @()
if (Test-Path (Join-Path $nodeDir 'node.exe')) { $prepend += $nodeDir }
if (Test-Path (Join-Path $pyDir 'python.exe')) { $prepend += $pyDir; $prepend += (Join-Path $pyDir 'Scripts') }
if ($prepend.Count -gt 0) {
  # Remove earlier copies of these paths so dot-sourcing twice does not keep growing PATH.
  $existing = ($env:PATH -split ';') | Where-Object { $_ -and ($prepend -notcontains $_) }
  $env:PATH = (($prepend + $existing) -join ';')
}

# Keep caches and temp files inside the project.
$cache = Join-Path $script:CrmRoot '.cache'
$tmp = Join-Path $script:CrmRoot '.tmp'
foreach ($d in @($cache, $tmp, (Join-Path $cache 'npm'), (Join-Path $cache 'pip'))) {
  if (-not (Test-Path $d)) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
}
$env:npm_config_cache = Join-Path $cache 'npm'
$env:npm_config_update_notifier = 'false'
$env:npm_config_fund = 'false'
$env:PIP_CACHE_DIR = Join-Path $cache 'pip'
$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $tools 'ms-playwright'
$env:TEMP = $tmp
$env:TMP = $tmp
$env:PYTHONUTF8 = '1'
