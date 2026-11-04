$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Write-Utf8([string]$Path, [string]$Text) {
    [IO.File]::WriteAllText($Path, $Text, [Text.UTF8Encoding]::new($false))
}
function Assert-Administrator {
    $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Abre PowerShell como administrador.' }
}
function New-AllinSecret {
    $bytes = New-Object byte[] 48
    $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $generator.GetBytes($bytes); return [Convert]::ToBase64String($bytes) } finally { $generator.Dispose() }
}
function Invoke-Checked([string]$Exe, [string[]]$Arguments) {
    $previousPreference=$ErrorActionPreference
    $exitCode=-1
    try {
        # Windows PowerShell 5.1 can treat ordinary native stderr progress as an error.
        $ErrorActionPreference='Continue'
        & $Exe @Arguments
        $exitCode=$LASTEXITCODE
    } finally { $ErrorActionPreference=$previousPreference }
    if ($exitCode -ne 0) { throw "Fallo $([IO.Path]::GetFileName($Exe)) (codigo $exitCode)." }
}
function Test-Package([string]$Package) {
    $manifest = Get-Content -LiteralPath (Join-Path $Package 'release.json') -Raw | ConvertFrom-Json
    if ($manifest.version -notmatch '^[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9.-]+)?$') { throw 'Version de paquete invalida.' }
    $prefix = [IO.Path]::GetFullPath($Package).TrimEnd('\') + '\'
    foreach ($item in $manifest.files.PSObject.Properties) {
        $path = [IO.Path]::GetFullPath((Join-Path $Package $item.Name))
        if (-not $path.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) { throw 'Ruta de paquete invalida.' }
        if ((Get-Item -LiteralPath $path).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Enlace no permitido.' }
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $item.Value) { throw "Huella invalida: $($item.Name)" }
    }
    return $manifest
}
function Set-ActiveRelease([string]$Root, [string]$Version) {
    Write-Utf8 (Join-Path $Root 'active.pending') (@{version=$Version} | ConvertTo-Json)
    Move-Item -LiteralPath (Join-Path $Root 'active.pending') -Destination (Join-Path $Root 'active.json') -Force
}
function Get-Release([string]$Root) {
    $version = (Get-Content -LiteralPath (Join-Path $Root 'active.json') -Raw | ConvertFrom-Json).version
    if ($version -notmatch '^[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9.-]+)?$') { throw 'Version invalida.' }
    return Join-Path $Root "releases\$version"
}
function Set-ReleaseEnvironment([string]$Root, [string]$Release) {
    $env:ALLIN_CONFIG_FILE = Join-Path $Root 'shared\config\server.env'
    $env:ALLIN_WEB_ROOT = Join-Path $Release 'application\web'
    $env:ALLIN_VERSION = Split-Path $Release -Leaf
    $env:UV_PYTHON_DOWNLOADS = 'never'
}
function Grant-ReleaseServiceRead([string]$Release) {
    # Only program files; never broaden access to shared configuration or data.
    Invoke-Checked 'icacls.exe' @($Release,'/grant:r','*S-1-5-19:(OI)(CI)RX','/T','/C') | Out-Null
    foreach ($relative in @('python\python.exe','venv\Scripts\python.exe','application\alembic.ini','tools\service_entry.py')) {
        $path=Join-Path $Release $relative
        $rules=(Get-Acl -LiteralPath $path).GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])
        $read=[Security.AccessControl.FileSystemRights]::ReadAndExecute
        $allowed=@($rules | Where-Object { $_.IdentityReference.Value -eq 'S-1-5-19' -and $_.AccessControlType -eq 'Allow' -and ($_.FileSystemRights -band $read) -eq $read })
        if ($allowed.Count -eq 0) { throw "LocalService no tiene lectura/ejecucion en $relative. No activar esta version." }
    }
}
function Prepare-Release([string]$Root, [string]$Package, [string]$Version) {
    $release = Join-Path $Root "releases\$Version"
    if (Test-Path -LiteralPath $release) { throw 'La version ya esta instalada.' }
    New-Item -ItemType Directory -Path $release | Out-Null
    Copy-Item -LiteralPath (Join-Path $Package 'application') -Destination $release -Recurse
    Copy-Item -LiteralPath (Join-Path $Package 'tools') -Destination $release -Recurse
    Copy-Item -LiteralPath (Join-Path $Package 'runtime\python') -Destination $release -Recurse
    $uv = Join-Path $Root 'runtime\uv.exe'
    Invoke-Checked $uv @('venv', '--python', (Join-Path $release 'python\python.exe'), (Join-Path $release 'venv')) | Out-Host
    Invoke-Checked $uv @('--no-cache','pip','install','--python',(Join-Path $release 'venv\Scripts\python.exe'), '--no-index', '--find-links', (Join-Path $Package 'wheelhouse'), 'allin-api==0.1.0','allin-worker==0.1.0') | Out-Host
    Copy-Item -LiteralPath (Join-Path $Package 'release.json') -Destination $release
    Grant-ReleaseServiceRead $release
    return $release
}
function New-AllinService([string]$Root, [string]$Name, [string]$Executable, [string]$Arguments, [string]$Dependencies) {
    $folder = Join-Path $Root 'services'
    $binary = Join-Path $folder "$Name.exe"
    Copy-Item -LiteralPath (Join-Path $Root 'runtime\WinSW-x64.exe') -Destination $binary
    $exeXml = [Security.SecurityElement]::Escape($Executable)
    $argXml = [Security.SecurityElement]::Escape($Arguments)
    $rootXml = [Security.SecurityElement]::Escape($Root)
    $stopXml = ''
    if ($Name -eq 'AppAllin-PostgreSQL') {
        $pgCtl=[Security.SecurityElement]::Escape((Join-Path $Root 'runtime\pgsql\bin\pg_ctl.exe'))
        $stopXml="<stopexecutable>$pgCtl</stopexecutable><stoparguments>-D &quot;$rootXml\shared\postgres&quot; -m fast -w stop</stoparguments>"
    }
    $xml = @"
<service><id>$Name</id><name>$Name</name><description>appAllin oficina</description>
<executable>$exeXml</executable><arguments>$argXml</arguments><workingdirectory>$rootXml</workingdirectory>
<startmode>Automatic</startmode><stoptimeout>180 sec</stoptimeout>
<serviceaccount><domain>NT AUTHORITY</domain><user>LocalService</user></serviceaccount>
<env name="ALLIN_CONFIG_FILE" value="$rootXml\shared\config\server.env"/>
<env name="XDG_DATA_HOME" value="$rootXml\shared\pki"/>
<env name="XDG_CONFIG_HOME" value="$rootXml\shared\pki"/>
<logpath>$rootXml\shared\logs</logpath><log mode="roll-by-size"><sizeThreshold>10240</sizeThreshold><keepFiles>5</keepFiles></log>
<onfailure action="restart" delay="15 sec"/>$Dependencies$stopXml</service>
"@
    Write-Utf8 (Join-Path $folder "$Name.xml") $xml
    Invoke-Checked $binary @('install')
}
function Wait-AllinHealth([int]$Port=8002) {
    for ($attempt=0; $attempt -lt 60; $attempt++) {
        try {
            $result = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 2
            if ($result.status -eq 'ok') { return }
        } catch { }
        Start-Sleep -Seconds 1
    }
    throw 'La API no respondio al control de salud.'
}
