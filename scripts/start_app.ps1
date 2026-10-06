param([switch]$NoOpen)

$ErrorActionPreference = 'Stop'
$appRoot = Split-Path -Parent $PSScriptRoot
$runtimeDir = Join-Path $appRoot 'data\local\runtime'
$webRoot = Join-Path $appRoot 'apps\web'
$appUrl = 'http://127.0.0.1:8002'

function Test-AllinApi {
    try {
        $health = Invoke-RestMethod -Uri "$appUrl/health" -TimeoutSec 2
        return $health.service -eq 'allin-api' -and $health.environment -eq 'analisis-base'
    } catch { return $false }
}

if (Test-AllinApi) {
    $markerPath = Join-Path $runtimeDir 'supervisor.json'
    $ownedSupervisor = $false
    if (Test-Path -LiteralPath $markerPath) {
        $marker = Get-Content -LiteralPath $markerPath -Raw | ConvertFrom-Json
        $ownerProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $($marker.pid)"
        $ownedSupervisor = $ownerProcess -and $ownerProcess.CommandLine -like "*$appRoot\scripts\serve_local.py*"
    }
    if (-not $ownedSupervisor) {
        throw 'Hay una API iniciada por separado. Cierra esa API antes de usar start_app.ps1 para iniciar tambien el worker.'
    }
    Write-Host "Allin ya esta encendido: $appUrl"
    if (-not $NoOpen) { Start-Process $appUrl }
    return
}

if (Get-NetTCPConnection -State Listen -LocalPort 8002 -ErrorAction SilentlyContinue) {
    throw 'El puerto 8002 esta ocupado por otro proceso. No se detuvo ningun proceso ajeno.'
}

Push-Location $appRoot
try {
    & (Join-Path $PSScriptRoot 'start_local.ps1')
    uv sync --frozen --all-packages
    if ($LASTEXITCODE -ne 0) { throw 'No se pudieron preparar las dependencias Python.' }
    uv run alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo actualizar el esquema de PostgreSQL.' }
    Push-Location $webRoot
    try {
        npm ci --no-fund --no-audit
        if ($LASTEXITCODE -ne 0) { throw 'No se pudieron preparar las dependencias web.' }
        npm run build
        if ($LASTEXITCODE -ne 0) { throw 'La web no pudo compilarse.' }
    } finally { Pop-Location }
    New-Item -ItemType Directory -Path $runtimeDir -Force | Out-Null
    $pythonExe = Join-Path $appRoot '.venv\Scripts\python.exe'
    $supervisor = Join-Path $PSScriptRoot 'serve_local.py'
    $process = Start-Process -FilePath $pythonExe -ArgumentList @('-u', "`"$supervisor`"") `
        -WorkingDirectory $appRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $runtimeDir 'supervisor.log') `
        -RedirectStandardError (Join-Path $runtimeDir 'supervisor-error.log')
    $deadline = (Get-Date).AddSeconds(30)
    while ((Get-Date) -lt $deadline -and -not $process.HasExited) {
        if (Test-AllinApi) {
            Write-Host "Allin listo: $appUrl"
            if (-not $NoOpen) { Start-Process $appUrl }
            return
        }
        Start-Sleep -Seconds 1
        $process.Refresh()
    }
    throw 'Allin no termino de iniciar. Revisa data/local/runtime/supervisor-error.log y api.log.'
} finally { Pop-Location }
