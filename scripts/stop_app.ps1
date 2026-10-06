$ErrorActionPreference = 'Stop'
$appRoot = Split-Path -Parent $PSScriptRoot
$runtimeDir = Join-Path $appRoot 'data\local\runtime'
$markerPath = Join-Path $runtimeDir 'supervisor.json'
if (-not (Test-Path -LiteralPath $markerPath)) {
    Write-Host 'No hay una sesion de start_app.ps1 registrada.'
    return
}
$marker = Get-Content -LiteralPath $markerPath -Raw | ConvertFrom-Json
$ownerProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $($marker.pid)"
if (-not $ownerProcess -or $ownerProcess.CommandLine -notlike "*$appRoot\scripts\serve_local.py*") {
    Remove-Item -LiteralPath $markerPath
    Write-Host 'La sesion anterior ya estaba cerrada. Se retiro su marcador temporal.'
    return
}
New-Item -ItemType Directory -Path $runtimeDir -Force | Out-Null
New-Item -ItemType File -Path (Join-Path $runtimeDir 'stop.request') -Force | Out-Null
$deadline = (Get-Date).AddSeconds(30)
while ((Test-Path -LiteralPath $markerPath) -and (Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 1
}
if (Test-Path -LiteralPath $markerPath) {
    throw 'No se confirmo el cierre del supervisor. Revisa los registros antes de detener PostgreSQL.'
}
Write-Host 'Web, API y worker detenidos. PostgreSQL conserva los datos y sigue encendido.'
