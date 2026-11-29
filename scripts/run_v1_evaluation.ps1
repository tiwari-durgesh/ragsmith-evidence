param(
    [ValidateSet('Run', 'Status')]
    [string]$Action = 'Status',
    [switch]$ApprovedEvaluation
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
if ((Get-Location).Path -ne $repoRoot) {
    throw 'Run this command from the repository root.'
}
if ($Action -eq 'Run' -and -not $ApprovedEvaluation) {
    throw 'Separate explicit release and inference approval is required.'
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
        if ($LASTEXITCODE -ne 0 -or $trackedChanges) {
            throw 'Tracked changes must be reviewed, committed and hash-frozen before evaluation.'
        }
        & $python -B -m app.research.evaluation_run run --approved-evaluation
    } else {
        & $python -B -m app.research.evaluation_run status
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Evaluation stopped with code $LASTEXITCODE. Preserve all records and inspect Status."
    }
} finally {
    $env:PYTHONDONTWRITEBYTECODE = $previousBytecode
    $env:GIT_OPTIONAL_LOCKS = $previousGitLocks
}
