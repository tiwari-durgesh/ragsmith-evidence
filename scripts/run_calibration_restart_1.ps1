param(
    [ValidateSet('Run', 'Status')]
    [string]$Action = 'Status',
    [switch]$ApprovedRestart
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
if ((Get-Location).Path -ne $repoRoot) {
    throw 'Run this command from the repository root.'
}
if ($Action -eq 'Run' -and -not $ApprovedRestart) {
    throw 'Separate explicit approval is required. Supply -ApprovedRestart only after that approval.'
}
$python = Join-Path $repoRoot '.venv-api\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw 'The pinned .venv-api environment is missing.'
}
$previousBytecode = $env:PYTHONDONTWRITEBYTECODE
$previousGitLocks = $env:GIT_OPTIONAL_LOCKS
try {
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $env:GIT_OPTIONAL_LOCKS = '0'
    if ($Action -eq 'Run') {
        $trackedChanges = & git status --porcelain --untracked-files=no
        if ($LASTEXITCODE -ne 0) {
            throw 'Could not verify the repository state.'
        }
        if ($trackedChanges) {
            throw 'Reviewed changes must be committed and hash-frozen before running. The restart directory was not reserved.'
        }
        & $python -B -m app.research.calibration_restart run --approved-restart
    } else {
        & $python -B -m app.research.calibration_restart status
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Restart command stopped with code $LASTEXITCODE. Preserve the directory and inspect Status."
    }
} finally {
    $env:PYTHONDONTWRITEBYTECODE = $previousBytecode
    $env:GIT_OPTIONAL_LOCKS = $previousGitLocks
}
