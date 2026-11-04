param([switch]$Force)
$ErrorActionPreference = 'Stop'
$appRoot = Split-Path -Parent $PSScriptRoot
$webRoot = Join-Path $appRoot 'apps\web'
$pythonExe = Join-Path $appRoot '.venv\Scripts\python.exe'
Push-Location $appRoot
try {
    if (-not $Force -and (Test-Path -LiteralPath $pythonExe)) {
        & $pythonExe scripts/preparation.py check
        if ($LASTEXITCODE -eq 0) { Write-Host 'Preparacion vigente.'; return }
    }
    uv sync --frozen --all-packages
    if ($LASTEXITCODE -ne 0) { throw 'No se pudieron preparar las dependencias Python.' }
    uv run alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo actualizar el esquema.' }
    uv run python -m allin_worker.main prepare-queries
    if ($LASTEXITCODE -ne 0) { throw 'No se pudieron preparar las consultas.' }
    & $pythonExe scripts/preparation.py web-dependencies
    $installWeb = $Force -or $LASTEXITCODE -ne 0
    Push-Location $webRoot
    try {
        if ($installWeb) {
            npm ci --no-fund --no-audit
            if ($LASTEXITCODE -ne 0) { throw 'No se pudieron preparar las dependencias web.' }
        }
        & $pythonExe (Join-Path $PSScriptRoot 'preparation.py') web-build
        if ($Force -or $LASTEXITCODE -ne 0) {
            npm run build
            if ($LASTEXITCODE -ne 0) { throw 'La web no pudo compilarse.' }
        } else { Write-Host 'Compilacion web vigente.' }
    } finally { Pop-Location }
    & $pythonExe scripts/preparation.py record
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo registrar la preparacion.' }
} finally { Pop-Location }
