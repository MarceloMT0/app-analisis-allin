param([string]$Root='C:\AppAllin',[Parameter(Mandatory=$true)][string]$Destination)
. (Join-Path $PSScriptRoot 'Office.Common.ps1')
Assert-Administrator
$certificate=Join-Path $Root 'shared\pki\pki\authorities\local\root.crt'
if (-not (Test-Path -LiteralPath $certificate)) { throw 'Caddy aun no genero la autoridad local. Revisa su servicio.' }
if (Test-Path -LiteralPath $Destination) { throw 'Usa un destino nuevo.' }
New-Item -ItemType Directory -Path $Destination | Out-Null
Copy-Item -LiteralPath $certificate -Destination (Join-Path $Destination 'appAllin-root.crt')
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Configurar-Cliente.ps1') -Destination $Destination
$network=Get-Content -LiteralPath (Join-Path $Root 'shared\config\network.json') -Raw | ConvertFrom-Json
Write-Utf8 (Join-Path $Destination 'client.json') (@{url="$($network.origin)/app";certificate_sha256=(Get-FileHash -LiteralPath $certificate -Algorithm SHA256).Hash.ToLowerInvariant()} | ConvertTo-Json)
Compress-Archive -Path (Join-Path $Destination '*') -DestinationPath "$Destination.zip"
Write-Host "Paquete publico: $Destination.zip"
