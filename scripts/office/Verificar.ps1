param([string]$Root='C:\AppAllin')
. (Join-Path $PSScriptRoot 'Office.Common.ps1')
$release=Get-Release $Root
Set-ReleaseEnvironment $Root $release
$network=Get-Content -LiteralPath (Join-Path $Root 'shared\config\network.json') -Raw | ConvertFrom-Json
Wait-AllinHealth $network.api_port
$services=@(Get-Service 'AppAllin-PostgreSQL','AppAllin-API','AppAllin-Worker','AppAllin-HTTPS')
$services | Select-Object Name,Status,StartType
if (@($services | Where-Object Status -ne Running).Count -gt 0) { throw 'Un servicio de appAllin no esta ejecutandose.' }
$web=Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$($network.api_port)/app" -TimeoutSec 15
if ($web.StatusCode -ne 200) { throw 'La web compilada no respondio.' }
Push-Location (Join-Path $release 'application')
try { Invoke-Checked (Join-Path $release 'venv\Scripts\python.exe') @('-m','alembic','check') } finally { Pop-Location }
Write-Host "Version $([IO.Path]::GetFileName($release)); URL $($network.origin)/app"
Write-Host 'Faltan pruebas LAN, reinicio y fuentes reales si no figuran en el informe de aceptacion.'
