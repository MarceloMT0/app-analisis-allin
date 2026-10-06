param(
    [string]$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
)

$ErrorActionPreference = 'Stop'
$qaRoot = Join-Path ([IO.Path]::GetTempPath()) ('allin-nav-' + [guid]::NewGuid().ToString('N'))
$resolvedTemp = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
$resolvedQa = [IO.Path]::GetFullPath($qaRoot)

if (-not $resolvedQa.StartsWith($resolvedTemp, [StringComparison]::OrdinalIgnoreCase)) {
    throw "La carpeta QA no pertenece al directorio temporal: $resolvedQa"
}

$cases = @(
    @{ File = 'Ficha Repuestos.xlsm'; Sheet = 'Ficha Componente'; Macro = 'Visual_Ficha_Apply' },
    @{ File = 'Analisis Repuestos.xlsm'; Sheet = 'Salidas Repetidas'; Macro = 'Visual_Analisis_Apply' },
    @{ File = 'Seguimiento Preventivos.xlsm'; Sheet = 'Seguimiento Padron'; Macro = 'Visual_Preventivos_Apply' },
    @{ File = 'Proyeccion Repuestos.xlsm'; Sheet = 'Demanda Componentes'; Macro = 'Visual_Proyeccion_Apply' }
)

$excel = $null
$results = @()
$copiedFiles = @()

try {
    New-Item -ItemType Directory -Path $resolvedQa | Out-Null
    foreach ($case in $cases) {
        $source = Join-Path $ProjectRoot $case.File
        $target = Join-Path $resolvedQa $case.File
        Copy-Item -LiteralPath $source -Destination $target
        $copiedFiles += $target
    }

    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $excel.EnableEvents = $false
    $excel.ScreenUpdating = $false
    $originalSecurity = $excel.AutomationSecurity
    $excel.AutomationSecurity = 1

    foreach ($case in $cases) {
        $path = Join-Path $resolvedQa $case.File
        $wb = $excel.Workbooks.Open($path, 0, $true)
        try {
            $ws = $wb.Worksheets.Item($case.Sheet)
            $ws.Activate()
            $before = $excel.ActiveSheet.Name
            $excel.Run("'$($wb.Name)'!$($case.Macro)")
            $after = $excel.ActiveSheet.Name
            $results += [pscustomobject]@{
                Archivo = $case.File
                Macro = $case.Macro
                Antes = $before
                Despues = $after
                Conservada = ($before -eq $after)
            }
            [void][Runtime.InteropServices.Marshal]::ReleaseComObject($ws)
        }
        finally {
            $wb.Close($false)
            [void][Runtime.InteropServices.Marshal]::ReleaseComObject($wb)
        }
    }

    $analysisPath = Join-Path $resolvedQa 'Analisis Repuestos.xlsm'
    $wb = $excel.Workbooks.Open($analysisPath, 0, $true)
    try {
        $ws = $wb.Worksheets.Item('Analisis General')
        $ws.Activate()
        $buttonAction = $ws.Shapes.Item('btnV5AGMatriz').OnAction
        if ($buttonAction -ne 'Visual_AG_ActualizarMatriz') {
            throw "Accion inesperada en btnV5AGMatriz: $buttonAction"
        }

        $analysisMacros = @(
            'Visual_AG_AplicarFiltros',
            'Visual_AG_LimpiarFiltros',
            'Visual_AG_ActualizarEvolucion',
            'Visual_AG_ActualizarRanking',
            'Visual_AG_ActualizarPareto',
            'Visual_AG_ActualizarMatriz'
        )
        foreach ($macro in $analysisMacros) {
            $ws.Activate()
            $before = $excel.ActiveSheet.Name
            $excel.Run("'$($wb.Name)'!$macro")
            $after = $excel.ActiveSheet.Name
            $results += [pscustomobject]@{
                Archivo = 'Analisis Repuestos.xlsm'
                Macro = $macro
                Antes = $before
                Despues = $after
                Conservada = ($before -eq $after)
            }
        }
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($ws)
    }
    finally {
        $wb.Close($false)
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($wb)
    }

    $results | Format-Table -AutoSize
    $failures = @($results | Where-Object { -not $_.Conservada })
    if ($failures.Count -gt 0) {
        throw 'Una o mas macros visuales cambiaron la hoja activa.'
    }
}
finally {
    if ($null -ne $excel) {
        try { $excel.AutomationSecurity = $originalSecurity } catch {}
        try { $excel.Quit() } catch {}
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($excel)
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()

    foreach ($path in $copiedFiles) {
        if (Test-Path -LiteralPath $path) {
            Remove-Item -LiteralPath $path -Force
        }
    }
    if (Test-Path -LiteralPath $resolvedQa) {
        Remove-Item -LiteralPath $resolvedQa -Force
    }
}
