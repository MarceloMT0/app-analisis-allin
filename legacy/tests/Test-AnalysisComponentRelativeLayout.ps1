param(
    [string]$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
)

$ErrorActionPreference = 'Stop'
$source = Join-Path $ProjectRoot 'Analisis Repuestos.xlsm'
$qaFile = Join-Path ([IO.Path]::GetTempPath()) ('allin-ac-layout-' + [guid]::NewGuid().ToString('N') + '.xlsm')
$resolvedTemp = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
$resolvedQa = [IO.Path]::GetFullPath($qaFile)

if (-not $resolvedQa.StartsWith($resolvedTemp, [StringComparison]::OrdinalIgnoreCase)) {
    throw "El archivo QA no pertenece al directorio temporal: $resolvedQa"
}

function Test-Contained {
    param($Object, $Target, [string]$Name)
    $epsilon = 0.75
    $inside = ($Object.Left -ge ($Target.Left - $epsilon)) -and
              ($Object.Top -ge ($Target.Top - $epsilon)) -and
              (($Object.Left + $Object.Width) -le ($Target.Left + $Target.Width + $epsilon)) -and
              (($Object.Top + $Object.Height) -le ($Target.Top + $Target.Height + $epsilon))
    if (-not $inside) {
        throw "$Name quedo fuera de su rango relativo."
    }
}

function Test-NoOverlap {
    param($First, $Second, [string]$Names)
    $overlap = ($First.Left -lt ($Second.Left + $Second.Width)) -and
               (($First.Left + $First.Width) -gt $Second.Left) -and
               ($First.Top -lt ($Second.Top + $Second.Height)) -and
               (($First.Top + $First.Height) -gt $Second.Top)
    if ($overlap) {
        throw "Se detecto superposicion: $Names"
    }
}

function Test-Button {
    param($Worksheet, [string]$ShapeName, [string]$TargetAddress)
    $shape = $Worksheet.Shapes.Item($ShapeName)
    $target = $Worksheet.Range($TargetAddress)
    try {
        if ($shape.Placement -ne 2) {
            throw "$ShapeName no usa xlMove. Placement=$($shape.Placement)"
        }
        Test-Contained $shape $target $ShapeName
    }
    finally {
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($target)
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($shape)
    }
}

function Test-ChartAndButtons {
    param(
        $Worksheet,
        [string]$ChartName,
        [string]$ChartTarget,
        [string[]]$ButtonNames,
        [string[]]$ButtonTargets
    )
    $chart = $Worksheet.ChartObjects($ChartName)
    $target = $Worksheet.Range($ChartTarget)
    try {
        if ($chart.Placement -ne 1) {
            throw "$ChartName no usa xlMoveAndSize. Placement=$($chart.Placement)"
        }
        Test-Contained $chart $target $ChartName
        for ($i = 0; $i -lt $ButtonNames.Count; $i++) {
            Test-Button $Worksheet $ButtonNames[$i] $ButtonTargets[$i]
            $button = $Worksheet.Shapes.Item($ButtonNames[$i])
            try { Test-NoOverlap $button $chart "$($ButtonNames[$i]) / $ChartName" }
            finally { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($button) }
        }
    }
    finally {
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($target)
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($chart)
    }
}

$excel = $null
try {
    Copy-Item -LiteralPath $source -Destination $resolvedQa
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $excel.EnableEvents = $false
    $excel.ScreenUpdating = $false
    $originalSecurity = $excel.AutomationSecurity
    $excel.AutomationSecurity = 1
    $wb = $excel.Workbooks.Open($resolvedQa, 0, $true)
    try {
        $ws = $wb.Worksheets.Item('Analisis Componentes')
        $ws.Activate()
        $excel.Run("'$($wb.Name)'!Visual_Analisis_Apply")

        $tests = @(
            @{ Macro = 'AllinComponentes_ActualizarConsumo'; Chart = 'chtV5ACConsumo'; ChartTarget = 'F17:W34'; Buttons = @('btnV5ACConsumo', 'btnV5ACConsumoFull'); Targets = @('S15:U16', 'V15:W16') },
            @{ Macro = 'AllinComponentes_ActualizarRanking'; Chart = 'chtV5ACRanking'; ChartTarget = 'I40:W56'; Buttons = @('btnV5ACRanking', 'btnV5ACRankingFull'); Targets = @('S38:U39', 'V38:W39') }
        )

        foreach ($test in $tests) {
            $ws.Activate()
            $excel.Run("'$($wb.Name)'!$($test.Macro)")
            if ($excel.ActiveSheet.Name -ne 'Analisis Componentes') {
                throw "$($test.Macro) cambio la hoja activa."
            }
            Test-ChartAndButtons $ws $test.Chart $test.ChartTarget $test.Buttons $test.Targets
            Write-Output "OK: $($test.Macro)"
        }

        $ws.Activate()
        $excel.Run("'$($wb.Name)'!AllinComponentes_ActualizarDetalle")
        Test-Button $ws 'btnV5ACDetalle' 'S90:U92'
        Test-Button $ws 'btnV5ACDetalleFull' 'V90:W92'
        Test-Button $ws 'btnV5ACAplicar' 'P1:S2'
        Test-Button $ws 'btnV5ACLimpiar' 'U1:W2'
        Write-Output 'OK: AllinComponentes_ActualizarDetalle'

        $performanceChart = $ws.ChartObjects('chtV5ACDesempeno')
        $performanceTarget = $ws.Range('J67:W82')
        try {
            if ($performanceChart.Placement -ne 1) {
                throw 'chtV5ACDesempeno no usa xlMoveAndSize.'
            }
            Test-Contained $performanceChart $performanceTarget 'chtV5ACDesempeno'
        }
        finally {
            [void][Runtime.InteropServices.Marshal]::ReleaseComObject($performanceTarget)
            [void][Runtime.InteropServices.Marshal]::ReleaseComObject($performanceChart)
        }
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($ws)
    }
    finally {
        $wb.Close($false)
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($wb)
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
    if (Test-Path -LiteralPath $resolvedQa) {
        Remove-Item -LiteralPath $resolvedQa -Force
    }
}
