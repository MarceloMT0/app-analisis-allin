param(
    [Parameter(Mandatory = $true)]
    [string]$SourceRoot,
    [string]$BatchId = (Get-Date -Format 'yyyyMMdd-HHmmss'),
    [string]$BatchRoot
)

$ErrorActionPreference = 'Stop'
$workspaceRoot = Split-Path -Parent $PSScriptRoot
$localDataRoot = [System.IO.Path]::GetFullPath((Join-Path $workspaceRoot 'data\local'))
if (-not $BatchRoot) {
    $BatchRoot = Join-Path $localDataRoot 'sources\batches'
}
$batchRootFull = [System.IO.Path]::GetFullPath($BatchRoot)
$allowedPrefix = $localDataRoot.TrimEnd('\') + '\'
if (-not $batchRootFull.StartsWith($allowedPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "BatchRoot debe permanecer dentro de $localDataRoot"
}
if ($BatchId -notmatch '^[0-9]{8}-[0-9]{6}$') {
    throw 'BatchId debe usar el formato yyyyMMdd-HHmmss.'
}

$sourceRootFull = (Resolve-Path -LiteralPath $SourceRoot).Path
$files = @(
    'BD_Flota_Allin.xlsx',
    'BD_Kilometraje_Allin.xlsx',
    'BD_SalidasERP.xlsx',
    'BD_Maestro_Componentes.xlsx',
    'BD_Plan_Componentes_Familia.xlsx',
    'BD_Historico_Preventivo_Allin.xlsx',
    'Parametros.xlsx'
)

foreach ($file in $files) {
    $source = Join-Path $sourceRootFull $file
    if (-not (Test-Path -LiteralPath $source -PathType Leaf)) {
        throw "Falta la fuente requerida: $source"
    }
}

New-Item -ItemType Directory -Path $batchRootFull -Force | Out-Null
$finalPath = Join-Path $batchRootFull $BatchId
$partialPath = $finalPath + '.partial'
if ((Test-Path -LiteralPath $finalPath) -or (Test-Path -LiteralPath $partialPath)) {
    throw "El lote ya existe o quedo incompleto: $BatchId"
}
New-Item -ItemType Directory -Path $partialPath | Out-Null

$manifestFiles = foreach ($file in $files) {
    $source = Join-Path $sourceRootFull $file
    $destination = Join-Path $partialPath $file
    Copy-Item -LiteralPath $source -Destination $destination
    $sourceHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $source).Hash.ToLowerInvariant()
    $destinationHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $destination).Hash.ToLowerInvariant()
    if ($sourceHash -ne $destinationHash) {
        throw "La copia no coincide con el original: $file"
    }
    [ordered]@{
        file_name = $file
        sha256 = $destinationHash
        size_bytes = (Get-Item -LiteralPath $destination).Length
    }
}

$manifest = [ordered]@{
    batch_id = $BatchId
    created_at = (Get-Date).ToUniversalTime().ToString('o')
    source_root = $sourceRootFull
    files = @($manifestFiles)
}
$manifest | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $partialPath 'manifest.json') -Encoding UTF8
Move-Item -LiteralPath $partialPath -Destination $finalPath
Write-Output $finalPath
