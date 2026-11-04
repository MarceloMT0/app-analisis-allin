param([string]$Root='C:\AppAllin',[Parameter(Mandatory=$true)][string]$Package)
. (Join-Path $PSScriptRoot 'Office.Common.ps1')
Assert-Administrator
$manifest=Test-Package $Package
$old=Get-Release $Root
$oldManifest=Get-Content -LiteralPath (Join-Path $old 'release.json') -Raw | ConvertFrom-Json
if ($manifest.version -eq $oldManifest.version) { throw 'Esa version ya esta activa.' }
Set-ReleaseEnvironment $Root $old
$currentSchema=& (Join-Path $old 'venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'schema.py')
if ($LASTEXITCODE -ne 0 -or $manifest.compatible_from -notcontains $currentSchema.Trim()) { throw 'Esquema incompatible con el paquete. No se modifico la instalacion.' }
Invoke-Checked (Join-Path $old 'venv\Scripts\python.exe') @((Join-Path $PSScriptRoot 'preflight_config.py'),'--root',$Root,'--package',$Package)
Invoke-Checked (Join-Path $old 'venv\Scripts\python.exe') @((Join-Path $PSScriptRoot 'check_capacity.py'))
$maintenance=Join-Path $Root 'shared\maintenance.json'
if (Test-Path -LiteralPath $maintenance) { throw 'Ya hay mantenimiento pendiente. Revisa el informe anterior.' }
Write-Utf8 $maintenance (@{started=(Get-Date).ToUniversalTime().ToString('o');version=$manifest.version} | ConvertTo-Json)
try {
    Invoke-Checked (Join-Path $old 'venv\Scripts\python.exe') @((Join-Path $PSScriptRoot 'maintenance_wait.py'))
    Stop-Service 'AppAllin-Worker'
    Stop-Service 'AppAllin-HTTPS'
    Stop-Service 'AppAllin-API'
    & (Join-Path $PSScriptRoot 'Respaldar.ps1') -Root $Root -Reason preupdate
    $new=Prepare-Release $Root $Package $manifest.version
    Set-ReleaseEnvironment $Root $new
    Push-Location (Join-Path $new 'application')
    try {
        Invoke-Checked (Join-Path $new 'venv\Scripts\python.exe') @('-m','alembic','upgrade','head')
        Invoke-Checked (Join-Path $new 'venv\Scripts\python.exe') @('-m','alembic','check')
        Invoke-Checked (Join-Path $new 'venv\Scripts\python.exe') @((Join-Path $new 'tools\prepare_version.py'),'--root',$Root,'--release',$new,'--version',$manifest.version)
    } finally { Pop-Location }
    Set-ActiveRelease $Root $manifest.version
    Start-Service 'AppAllin-API'
    $network=Get-Content -LiteralPath (Join-Path $Root 'shared\config\network.json') -Raw | ConvertFrom-Json
    Wait-AllinHealth $network.api_port
    $web=Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$($network.api_port)/app" -TimeoutSec 15
    if ($web.StatusCode -ne 200) { throw 'La web nueva no respondio.' }
    Start-Service 'AppAllin-Worker'
    Start-Service 'AppAllin-HTTPS'
    Remove-Item -LiteralPath $maintenance
    Write-Utf8 (Join-Path $new 'installed.ok') ((Get-Date).ToUniversalTime().ToString('o'))
    $releaseParent=[IO.Path]::GetFullPath((Join-Path $Root 'releases'))
    $successful=@(Get-ChildItem -LiteralPath $releaseParent -Directory | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'installed.ok') } | Sort-Object LastWriteTime -Descending)
    foreach ($obsolete in ($successful | Select-Object -Skip 3)) {
        $resolved=[IO.Path]::GetFullPath($obsolete.FullName)
        if ([IO.Directory]::GetParent($resolved).FullName -ne $releaseParent -or $resolved -eq $new -or $obsolete.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'No se pudo verificar una version antigua para retirar.' }
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }
    Write-Host "Version $($manifest.version) activa; datos y cuentas conservados."
} catch {
    # Code rollback is safe only if no migration started or both releases declare the same schema.
    $actualSchema=& (Join-Path $old 'venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'schema.py')
    if ($LASTEXITCODE -eq 0 -and $oldManifest.code_rollback_schemas -contains $actualSchema.Trim()) {
        Get-Service 'AppAllin-API','AppAllin-HTTPS','AppAllin-Worker' | Where-Object Status -eq Running | Stop-Service
        Set-ActiveRelease $Root $oldManifest.version
        Start-Service 'AppAllin-API'; Start-Service 'AppAllin-HTTPS'
        Remove-Item -LiteralPath $maintenance -ErrorAction SilentlyContinue
        Start-Service 'AppAllin-Worker'
        Write-Host 'Se recupero el codigo anterior. No se restauro ni borro la BD.'
    } else { Write-Host 'Migracion iniciada: mantenimiento conservado. No se restaura una BD antigua automaticamente. Sigue RECUPERACION.md.' }
    throw
}
