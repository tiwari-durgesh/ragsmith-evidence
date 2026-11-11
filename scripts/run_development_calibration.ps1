param(
    [ValidateSet('Run', 'Status', 'Commit')]
    [string]$Action = 'Run'
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
if ((Get-Location).Path -ne $repoRoot) {
    throw 'Run this command from the repository root.'
}
$python = Join-Path $repoRoot '.venv-api\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw 'The pinned .venv-api Python environment is missing.'
}
& $python -m app.research.calibration_run $Action.ToLowerInvariant()
if ($LASTEXITCODE -ne 0) {
    throw "Calibration command stopped with exit code $LASTEXITCODE. Read status before taking another action."
}
