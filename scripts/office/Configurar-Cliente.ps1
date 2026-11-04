param([string]$Package=$PSScriptRoot)
$ErrorActionPreference='Stop'
$config=Get-Content -LiteralPath (Join-Path $Package 'client.json') -Raw | ConvertFrom-Json
$certificate=Join-Path $Package 'appAllin-root.crt'
if ((Get-FileHash -LiteralPath $certificate -Algorithm SHA256).Hash.ToLowerInvariant() -ne $config.certificate_sha256) { throw 'El certificado no coincide con el paquete del servidor.' }
Import-Certificate -FilePath $certificate -CertStoreLocation 'Cert:\CurrentUser\Root' | Out-Null
$shell=New-Object -ComObject WScript.Shell
$shortcut=$shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'appAllin.url'))
$shortcut.TargetPath=$config.url
$shortcut.Save()
Write-Host "Acceso creado: $($config.url)"
