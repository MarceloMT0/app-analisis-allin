param([string]$Root='C:\AppAllin',[string[]]$AuthorizedSubnet=@('LocalSubnet'))
. (Join-Path $PSScriptRoot 'Office.Common.ps1')
Assert-Administrator
$network=Get-Content -LiteralPath (Join-Path $Root 'shared\config\network.json') -Raw | ConvertFrom-Json
Wait-AllinHealth $network.api_port
if (Get-NetFirewallRule -Name 'AppAllin-HTTPS-LAN' -ErrorAction SilentlyContinue) { throw 'La regla ya existe; revisala antes de modificarla.' }
New-NetFirewallRule -Name 'AppAllin-HTTPS-LAN' -DisplayName 'appAllin HTTPS red local' -Direction Inbound -Action Allow -Protocol TCP -LocalPort $network.https_port -RemoteAddress $AuthorizedSubnet -Profile Domain,Private | Out-Null
Write-Host "Entrada habilitada: $($network.origin)/app. PostgreSQL y API siguen en loopback."
