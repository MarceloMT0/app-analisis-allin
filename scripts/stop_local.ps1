$ErrorActionPreference = 'Stop'
$workspaceRoot = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $workspaceRoot '.env'
$composeFile = Join-Path $workspaceRoot 'infra\compose.yaml'

& (Join-Path $PSScriptRoot 'stop_app.ps1')

if (Test-Path -LiteralPath $envFile -PathType Leaf) {
    docker compose --env-file $envFile -f $composeFile down
    if ($LASTEXITCODE -ne 0) {
        throw 'No se pudo detener el entorno local de appAllin.'
    }
}

docker desktop stop
if ($LASTEXITCODE -ne 0) {
    throw 'Docker Desktop no pudo cerrarse correctamente.'
}

Write-Host 'Entorno local detenido. El volumen de PostgreSQL se conserva.'
