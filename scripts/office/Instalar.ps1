param(
    [string]$Root='C:\AppAllin',
    [string]$Package=(Split-Path $PSScriptRoot -Parent),
    [Parameter(Mandatory=$true)][string]$InitialData,
    [Parameter(Mandatory=$true)][string]$RecoveryKeyFile,
    [Parameter(Mandatory=$true)][string]$OneDriveBackupFolder,
    [int]$ApiPort=8002,[int]$DatabasePort=5434,[int]$HttpsPort=8443,
    [switch]$Recovery,[switch]$PreserveData
)
. (Join-Path $PSScriptRoot 'Office.Common.ps1')
Assert-Administrator
$Root=[IO.Path]::GetFullPath($Root)
if (Test-Path -LiteralPath $Root) { throw 'Instalacion inicial: la carpeta debe ser nueva.' }
if (-not [Environment]::Is64BitOperatingSystem) { throw 'Windows x64 requerido.' }
if (-not (Test-Path -LiteralPath $OneDriveBackupFolder -PathType Container)) { throw 'Falta la carpeta restringida de OneDrive.' }
foreach ($port in @($ApiPort,$DatabasePort,$HttpsPort)) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) { throw "Puerto $port ocupado. No se modifico el proceso existente." }
}
$manifest=Test-Package $Package
$dataHashFile="$InitialData.sha256"
if (-not (Test-Path -LiteralPath $dataHashFile)) { throw 'Falta el SHA-256 del paquete privado de datos.' }
$expectedDataHash=([IO.File]::ReadAllText($dataHashFile)).Trim().Split(' ')[0]
if ((Get-FileHash -LiteralPath $InitialData -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedDataHash.ToLowerInvariant()) { throw 'La huella del paquete privado no coincide.' }
if ([IO.DriveInfo]::new([IO.Path]::GetPathRoot($Root)).AvailableFreeSpace -lt 40GB) { throw 'Se requieren al menos 40 GB libres para instalar y verificar la copia inicial.' }
New-Item -ItemType Directory -Path $Root | Out-Null
foreach ($name in @('runtime','releases','services','shared\config','shared\postgres','shared\sources\batches','shared\bridge\inbox','shared\logs','shared\pki','shared\backups')) {
    New-Item -ItemType Directory -Path (Join-Path $Root $name) -Force | Out-Null
}
Copy-Item -LiteralPath (Join-Path $Package 'tools') -Destination $Root -Recurse
Copy-Item -LiteralPath (Join-Path $Package 'runtime\python') -Destination (Join-Path $Root 'runtime') -Recurse
foreach ($name in @('uv.exe','WinSW-x64.exe')) { Copy-Item -LiteralPath (Join-Path $Package "runtime\$name") -Destination (Join-Path $Root 'runtime') }
Expand-Archive -LiteralPath (Join-Path $Package 'runtime\postgresql.zip') -DestinationPath (Join-Path $Root 'runtime')
Expand-Archive -LiteralPath (Join-Path $Package 'runtime\caddy.zip') -DestinationPath (Join-Path $Root 'runtime\caddy')
Invoke-Checked 'icacls.exe' @($Root,'/inheritance:r','/grant:r','*S-1-5-18:(OI)(CI)F','*S-1-5-32-544:(OI)(CI)F','*S-1-5-19:(OI)(CI)RX','*S-1-5-32-545:(OI)(CI)RX')
$shared=Join-Path $Root 'shared'
Invoke-Checked 'icacls.exe' @($shared,'/inheritance:r','/grant:r','*S-1-5-18:(OI)(CI)F','*S-1-5-32-544:(OI)(CI)F','*S-1-5-19:(OI)(CI)F')
$release=Prepare-Release $Root $Package $manifest.version
Set-ActiveRelease $Root $manifest.version
Set-ReleaseEnvironment $Root $release
$python=Join-Path $release 'venv\Scripts\python.exe'
$pg=Join-Path $Root 'runtime\pgsql\bin'
$ownerPassword=New-AllinSecret
$appPassword=New-AllinSecret
$pwfile=Join-Path $shared 'config\initdb-password.private'
Write-Utf8 $pwfile $ownerPassword
try {
    Invoke-Checked (Join-Path $pg 'initdb.exe') @('-D',(Join-Path $shared 'postgres'),'-U','allin_owner','--auth=scram-sha-256','--encoding=UTF8','--pwfile',$pwfile)
} finally { Remove-Item -LiteralPath $pwfile -Force }
Invoke-Checked 'icacls.exe' @((Join-Path $shared 'postgres'),'/grant:r','*S-1-5-19:(OI)(CI)F','/T','/C')
Add-Content -LiteralPath (Join-Path $shared 'postgres\postgresql.conf') -Value "`nlisten_addresses = '127.0.0.1'`nport = $DatabasePort`npassword_encryption = 'scram-sha-256'`ntimezone = 'America/Lima'"
Write-Utf8 (Join-Path $shared 'config\database-admin.json') (@{port=$DatabasePort;owner_password=$ownerPassword;app_password=$appPassword} | ConvertTo-Json)
New-AllinService $Root 'AppAllin-PostgreSQL' (Join-Path $pg 'postgres.exe') "-D `"$shared\postgres`"" ''
Start-Service 'AppAllin-PostgreSQL'
Start-Sleep -Seconds 3
Invoke-Checked $python @((Join-Path $Root 'tools\bootstrap_database.py'),(Join-Path $shared 'config\database-admin.json'))
Invoke-Checked 'icacls.exe' @((Join-Path $shared 'config\database-admin.json'),'/inheritance:r','/grant:r','*S-1-5-18:F','*S-1-5-32-544:F')
$dburl=[IO.File]::ReadAllText((Join-Path $shared 'config\database-url.private'))
$origin="https://$($env:COMPUTERNAME):$HttpsPort"
$envText=@"
APP_ENV=office
DATABASE_URL=$dburl
ALLIN_AUTH_ENABLED=true
ALLIN_COOKIE_SECURE=true
ALLIN_PUBLIC_ORIGIN=$origin
ALLIN_SHARED_ROOT='$shared'
ALLIN_SOURCE_BATCH_ROOT='$shared\sources\batches'
ALLIN_INGESTION_ENABLED=true
"@
Write-Utf8 (Join-Path $shared 'config\server.env') $envText
Remove-Item -LiteralPath (Join-Path $shared 'config\database-url.private') -Force
Write-Utf8 (Join-Path $shared 'config\network.json') (@{api_port=$ApiPort;https_port=$HttpsPort;database_port=$DatabasePort;origin=$origin} | ConvertTo-Json)
Write-Utf8 (Join-Path $shared 'config\backup.json') (@{onedrive_restricted_folder=$OneDriveBackupFolder} | ConvertTo-Json)
if ($PreserveData) {
    Write-Utf8 (Join-Path $shared 'automatic-sources.json') '{"sources":["kilometraje","salidas"]}'
}
Invoke-Checked $python @((Join-Path $Root 'tools\office_data.py'),'restore','--pg-bin',$pg,'--root',$Root,'--file',$InitialData,'--owner-config',(Join-Path $shared 'config\database-admin.json'))
$maintenance=Join-Path $shared 'maintenance.json'
Write-Utf8 $maintenance (@{version=$manifest.version;reason='initial_preparation'} | ConvertTo-Json)
Push-Location (Join-Path $release 'application')
try {
    Invoke-Checked $python @('-m','alembic','upgrade','head')
    Invoke-Checked $python @('-m','alembic','check')
    if (-not $PreserveData) {
        Invoke-Checked $python @((Join-Path $release 'tools\prepare_version.py'),'--root',$Root,'--release',$release,'--version',$manifest.version)
    }
} finally { Pop-Location }
$keyCommand='key-init'
if ($Recovery) { $keyCommand='key-import' }
Invoke-Checked $python @((Join-Path $Root 'tools\office_data.py'),$keyCommand,'--pg-bin',$pg,'--root',$Root,'--recovery-file',$RecoveryKeyFile)
Invoke-Checked 'icacls.exe' @($RecoveryKeyFile,'/inheritance:r','/grant:r','*S-1-5-32-544:F','*S-1-5-18:F')
if (-not $Recovery) { Invoke-Checked $python @('-m','allin_api.accounts','create','administrador','--role','admin') }
$rootCaddy=$shared.Replace('\','/')
$caddy=@"
{
    admin off
    skip_install_trust
    auto_https disable_redirects
    storage file_system {
        root "$rootCaddy/pki"
    }
}
$origin {
    tls internal
    reverse_proxy 127.0.0.1:$ApiPort
}
"@
Write-Utf8 (Join-Path $shared 'config\Caddyfile') $caddy
New-AllinService $Root 'AppAllin-API' (Join-Path $Root 'runtime\python\python.exe') "`"$Root\tools\service_entry.py`" api --root `"$Root`"" '<depend>AppAllin-PostgreSQL</depend>'
New-AllinService $Root 'AppAllin-Worker' (Join-Path $Root 'runtime\python\python.exe') "`"$Root\tools\service_entry.py`" worker --root `"$Root`"" '<depend>AppAllin-PostgreSQL</depend>'
New-AllinService $Root 'AppAllin-HTTPS' (Join-Path $Root 'runtime\caddy\caddy.exe') "run --config `"$shared\config\Caddyfile`" --adapter caddyfile" '<depend>AppAllin-API</depend>'
Start-Service 'AppAllin-API'; Wait-AllinHealth $ApiPort
Start-Service 'AppAllin-Worker'; Start-Service 'AppAllin-HTTPS'
Remove-Item -LiteralPath $maintenance
Write-Utf8 (Join-Path $release 'installed.ok') ((Get-Date).ToUniversalTime().ToString('o'))
Write-Host 'Instalacion local lista. Ejecuta Verificar.ps1, configura el puente y prueba un cliente antes de abrir la LAN.'
