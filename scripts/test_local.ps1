$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$tempRoot = Join-Path $root 'data/local/test-tmp'
$previous = $env:PYTEST_DEBUG_TEMPROOT
foreach ($folder in 'data','data/local') {
    $parent = Get-Item -LiteralPath (Join-Path $root $folder)
    if ($parent.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw 'El directorio temporal de pruebas debe estar en el proyecto.'
    }
}
New-Item -ItemType Directory -Path $tempRoot -Force | Out-Null
$tempPath = Get-Item -LiteralPath $tempRoot
if ($tempPath.Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw 'El directorio temporal de pruebas no puede ser un enlace.'
}
Push-Location $root
try {
    $env:PYTEST_DEBUG_TEMPROOT = $tempRoot
    uv run pytest -q -o tmp_path_retention_policy=failed -o tmp_path_retention_count=1 @args
    $result = $LASTEXITCODE
} finally {
    $env:PYTEST_DEBUG_TEMPROOT = $previous
    Pop-Location
}
exit $result
